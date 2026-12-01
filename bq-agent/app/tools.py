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

"""Read-only BigQuery semantic search tool for historical engineering incidents."""

from __future__ import annotations

import logging
import os
import re
import threading

import google.auth
from google import genai
from google.cloud import bigquery

logger = logging.getLogger(__name__)

DEFAULT_BQ_DATASET = "code_assist_bugs"
DEFAULT_BQ_TABLE = "known_bugs"
DEFAULT_BQ_LOCATION = "us-central1"
DEFAULT_EMBEDDING_MODEL = "text-embedding-004"

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_thread_local = threading.local()


def _resolve_project_id() -> str:
    """Resolves the GCP project ID from environment variables or ADC."""
    project_id = os.getenv("BQ_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    if project_id:
        return project_id
    _, detected_project = google.auth.default()
    if not detected_project:
        raise RuntimeError(
            "Unable to determine GCP project ID from GOOGLE_CLOUD_PROJECT or ADC."
        )
    return detected_project


def _validate_identifier(value: str, label: str) -> str:
    """Validates a BigQuery project/dataset/table identifier before SQL formatting."""
    if not _IDENTIFIER_RE.fullmatch(value):
        raise ValueError(f"Invalid BigQuery {label} identifier: {value!r}")
    return value


def _get_genai_client(project_id: str, location: str) -> genai.Client:
    """Returns a thread-local Vertex AI GenAI client for query embeddings."""
    cache: dict[tuple[str, str], genai.Client] = (
        getattr(_thread_local, "genai_clients", None) or {}
    )
    _thread_local.genai_clients = cache
    key = (project_id, location)
    if key not in cache:
        cache[key] = genai.Client(
            vertexai=True,
            project=project_id,
            location=location,
        )
    return cache[key]


def _get_bq_client(project_id: str, location: str) -> bigquery.Client:
    """Returns a thread-local BigQuery client using Application Default Credentials."""
    cache: dict[tuple[str, str], bigquery.Client] = (
        getattr(_thread_local, "bq_clients", None) or {}
    )
    _thread_local.bq_clients = cache
    key = (project_id, location)
    if key not in cache:
        cache[key] = bigquery.Client(project=project_id, location=location)
    return cache[key]


def _embed_query(
    query: str,
    *,
    project_id: str,
    location: str,
    embedding_model: str,
) -> list[float]:
    """Embeds a free-text query string with the configured Vertex AI embedding model."""
    client = _get_genai_client(project_id=project_id, location=location)
    response = client.models.embed_content(
        model=embedding_model,
        contents=query,
    )
    if not response.embeddings or not response.embeddings[0].values:
        raise RuntimeError(
            f"Embedding model '{embedding_model}' returned an empty vector."
        )
    return [float(v) for v in response.embeddings[0].values]


def find_similar_bugs(query: str) -> str:
    """Searches the internal BigQuery bug database for similar past software incidents.

    Embeds the problem description and performs semantic vector search over historical
    engineering incidents to find matching bugs and how they were resolved.

    Args:
        query: Free-text software problem description (exception, key stack-trace
            terms, language/framework, and symptom).

    Returns:
        Formatted string listing the top matching incidents (`bug_id`, `title`,
        `cosine_distance`, `description`, and `resolution`), a clear message when no
        similar bugs are found, or a graceful degradation message on service errors.
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return "No similar bugs found: the problem query was empty."

    try:
        project_id = _validate_identifier(_resolve_project_id(), "project")
        dataset = _validate_identifier(
            os.getenv("BQ_DATASET", DEFAULT_BQ_DATASET), "dataset"
        )
        table = _validate_identifier(os.getenv("BQ_TABLE", DEFAULT_BQ_TABLE), "table")
        location = os.getenv("BQ_LOCATION", DEFAULT_BQ_LOCATION)
        embedding_model = os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)

        query_vector = _embed_query(
            cleaned_query,
            project_id=project_id,
            location=location,
            embedding_model=embedding_model,
        )
    except Exception as exc:
        logger.warning("Failed to generate query embedding: %s", exc, exc_info=True)
        return (
            "Bug database search is temporarily unavailable while generating "
            f"embeddings ({type(exc).__name__}). Do not invent incidents or fixes."
        )

    sql = f"""
    SELECT
      base.bug_id AS bug_id,
      base.title AS title,
      base.description AS description,
      base.resolution AS resolution,
      distance
    FROM VECTOR_SEARCH(
      TABLE `{project_id}.{dataset}.{table}`,
      'description_embedding',
      (SELECT @query_embedding AS embedding),
      query_column_to_search => 'embedding',
      top_k => 3,
      distance_type => 'COSINE'
    )
    ORDER BY distance ASC
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ArrayQueryParameter("query_embedding", "FLOAT64", query_vector)
        ]
    )

    try:
        bq_client = _get_bq_client(project_id=project_id, location=location)
        rows = list(
            bq_client.query(sql, job_config=job_config, location=location).result()
        )
    except Exception as exc:
        logger.warning("BigQuery VECTOR_SEARCH failed: %s", exc, exc_info=True)
        return (
            "Bug database search is temporarily unavailable while querying BigQuery "
            f"({type(exc).__name__}). Do not invent incidents or fixes."
        )

    if not rows:
        return "No similar bugs found in the internal bug database."

    formatted_matches: list[str] = []
    for idx, row in enumerate(rows, start=1):
        distance = float(row.distance) if row.distance is not None else float("nan")
        formatted_matches.append(
            f"Match {idx}:\n"
            f"  bug_id: {row.bug_id}\n"
            f"  title: {row.title}\n"
            f"  cosine_distance: {distance:.4f}\n"
            f"  description: {row.description}\n"
            f"  resolution: {row.resolution}"
        )

    return "\n\n".join(formatted_matches)
