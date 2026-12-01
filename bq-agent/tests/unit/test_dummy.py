# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for bq-agent tool, configuration, and A2A agent card."""

from __future__ import annotations

import importlib
import inspect
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import app.tools as tools_module
from app.tools import find_similar_bugs


def test_find_similar_bugs_signature() -> None:
    """Verify exact signature `find_similar_bugs(query: str) -> str`."""
    sig = inspect.signature(find_similar_bugs)
    params = list(sig.parameters.values())
    assert len(params) == 1
    assert params[0].name == "query"
    assert params[0].default is inspect.Parameter.empty


def test_find_similar_bugs_empty_query() -> None:
    """Verify empty/whitespace queries return a clear message without API calls."""
    result = find_similar_bugs("   ")
    assert isinstance(result, str)
    assert "no similar bugs found" in result.lower()


def test_find_similar_bugs_retrieval_and_formatting(monkeypatch) -> None:
    """Verify 768-dim embedding, VECTOR_SEARCH query parameters, and output format."""
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-proj")
    monkeypatch.setenv("BQ_DATASET", "code_assist_bugs")
    monkeypatch.setenv("BQ_TABLE", "known_bugs")
    monkeypatch.setenv("BQ_LOCATION", "us-central1")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-004")

    fake_vector = [0.01] * 768
    mock_genai = MagicMock()
    mock_genai.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=fake_vector)]
    )

    fake_rows = [
        SimpleNamespace(
            bug_id="BUG-1001",
            title="FastAPI service returns 500 on startup after dependency bump",
            description="After upgrading pydantic from v1 to v2, startup fails.",
            resolution="Pin pydantic<2 or migrate validators to v2.",
            distance=0.1359,
        )
    ]
    mock_bq = MagicMock()
    mock_bq.query.return_value.result.return_value = fake_rows

    with (
        patch.object(
            tools_module, "_get_genai_client", return_value=mock_genai
        ) as get_genai,
        patch.object(tools_module, "_get_bq_client", return_value=mock_bq) as get_bq,
    ):
        output = find_similar_bugs("FastAPI 500 startup pydantic")

    get_genai.assert_called_once_with(project_id="test-proj", location="us-central1")
    mock_genai.models.embed_content.assert_called_once_with(
        model="text-embedding-004",
        contents="FastAPI 500 startup pydantic",
    )
    get_bq.assert_called_once_with(project_id="test-proj", location="us-central1")

    (sql_arg,) = mock_bq.query.call_args.args
    kwargs = mock_bq.query.call_args.kwargs
    assert "VECTOR_SEARCH" in sql_arg
    assert "`test-proj.code_assist_bugs.known_bugs`" in sql_arg
    assert "'description_embedding'" in sql_arg
    assert "distance_type => 'COSINE'" in sql_arg
    assert "top_k => 3" in sql_arg
    assert "ORDER BY distance ASC" in sql_arg
    assert kwargs["location"] == "us-central1"

    params = kwargs["job_config"].query_parameters
    assert len(params) == 1
    assert params[0].name == "query_embedding"
    assert params[0].array_type == "FLOAT64"
    assert len(params[0].values) == 768

    assert "BUG-1001" in output
    assert "FastAPI service returns 500 on startup after dependency bump" in output
    assert "Pin pydantic<2 or migrate validators to v2." in output
    assert "0.1359" in output


def test_find_similar_bugs_no_rows(monkeypatch) -> None:
    """Verify clear message when BigQuery yields zero rows."""
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-proj")
    mock_genai = MagicMock()
    mock_genai.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 768)]
    )
    mock_bq = MagicMock()
    mock_bq.query.return_value.result.return_value = []

    with (
        patch.object(tools_module, "_get_genai_client", return_value=mock_genai),
        patch.object(tools_module, "_get_bq_client", return_value=mock_bq),
    ):
        output = find_similar_bugs("obscure error")

    assert "no similar bugs found" in output.lower()


def test_find_similar_bugs_graceful_degradation_on_embedding_error(monkeypatch) -> None:
    """Verify embedding API failure returns graceful string instead of raising."""
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-proj")
    with patch.object(
        tools_module,
        "_get_genai_client",
        side_effect=RuntimeError("Vertex unavailable"),
    ):
        output = find_similar_bugs("some crash")

    assert "temporarily unavailable" in output.lower()


def test_find_similar_bugs_graceful_degradation_on_bigquery_error(monkeypatch) -> None:
    """Verify BigQuery failure returns graceful string instead of raising."""
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-proj")
    mock_genai = MagicMock()
    mock_genai.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 768)]
    )
    mock_bq = MagicMock()
    mock_bq.query.side_effect = RuntimeError("BigQuery timeout")

    with (
        patch.object(tools_module, "_get_genai_client", return_value=mock_genai),
        patch.object(tools_module, "_get_bq_client", return_value=mock_bq),
    ):
        output = find_similar_bugs("some crash")

    assert "temporarily unavailable" in output.lower()


def test_model_loaded_from_env(monkeypatch) -> None:
    """Verify agent reads MODEL dynamically from config and does not hardcode it."""
    import app.agent as agent_module

    monkeypatch.setenv("MODEL", "gemini-3.5-flash")
    reloaded = importlib.reload(agent_module)
    assert reloaded.MODEL == "gemini-3.5-flash"
    assert reloaded.root_agent.name == "bq_agent"
    assert reloaded.app.name == "app"


def test_a2a_agent_card_single_skill_and_public_url(monkeypatch) -> None:
    """Verify A2A agent card advertises APP_URL, single skill, and example query."""
    public_url = "http://203.0.113.42:8080"
    monkeypatch.setenv("APP_URL", public_url)
    monkeypatch.setenv("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "false")

    import app.fast_api_app as fast_api_module

    reloaded_app = importlib.reload(fast_api_module).app
    with TestClient(reloaded_app) as client:
        for path in (
            "/a2a/app/.well-known/agent-card.json",
            "/.well-known/agent-card.json",
        ):
            resp = client.get(path)
            assert resp.status_code == 200, f"Failed on {path}"
            card = resp.json()

            skills = card.get("skills", [])
            assert len(skills) == 1, (
                f"Expected single skill, got {len(skills)}: {skills}"
            )
            skill = skills[0]
            assert skill["examples"] == [
                "FastAPI returns a 500 on startup after a dependency bump."
            ]

            interfaces = card.get("supportedInterfaces", [])
            assert any(i.get("url") == f"{public_url}/a2a/app" for i in interfaces), (
                f"Expected reachable URL in supportedInterfaces: {interfaces}"
            )
            assert card.get("url") == f"{public_url}/a2a/app"
