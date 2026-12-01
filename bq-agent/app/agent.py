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

"""Bug Database specialist agent (ADK + BigQuery semantic search over A2A)."""

import os

from dotenv import load_dotenv
from google.adk.a2a import _compat
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from app.tools import find_similar_bugs

load_dotenv()

MODEL = os.environ["MODEL"]

BUG_SEARCH_SKILL = _compat.build_agent_skill(
    id="find_similar_bugs",
    name="Semantic Bug Database Search",
    description=(
        "Performs semantic (meaning-based) search over the internal BigQuery "
        "database of past software engineering incidents and returns matching "
        "bugs with their resolutions."
    ),
    examples=["FastAPI returns a 500 on startup after a dependency bump."],
    input_modes=["text/plain"],
    output_modes=["text/plain"],
    tags=["bugs", "incidents", "bigquery", "semantic-search"],
)

AGENT_INSTRUCTION = """You are a specialist Bug Database assistant that answers one question well:
"Have we seen this software problem before, and how was it fixed?"

Rules:
1. For every reported software problem, error, exception, stack trace, or symptom, ALWAYS call `find_similar_bugs` with a focused description of the problem.
2. Evaluate the returned matches carefully using both their text (`title`, `description`, `resolution`) and `cosine_distance` (lower is closer; 0.0 is identical, whereas distances above ~0.55 typically indicate weak or unrelated neighbors).
3. Stay strictly grounded in what `find_similar_bugs` returns:
   - Summarize ONLY returned incidents that actually match or are relevant to the reported problem.
   - Cite every `bug_id` used (for example, `BUG-1001`) alongside its concrete `resolution`.
   - Be concise and practical.
4. NEVER invent, guess, or extrapolate `bug_id`s, incident titles, root causes, or fixes from general knowledge.
5. If `find_similar_bugs` returns "No similar bugs found" OR none of the returned incidents are relevant to the reported problem, state clearly that no matching past incidents were found in the internal bug database (and do not cite unrelated `bug_id`s or fabricate fixes).
6. If `find_similar_bugs` reports that the search service is temporarily unavailable, report that unavailability clearly without guessing a resolution.
"""

root_agent = Agent(
    # Keep in sync with create_params.root_agent_name in agents-cli-manifest.yaml:
    # telemetry reports this name as gen_ai.agent.name, and agents-cli reports the
    # manifest's value. Renaming the agent only here makes the two disagree, and
    # anything selecting traces by name stops finding this agent's.
    name="bq_agent",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    description=(
        "Performs semantic search over the internal BigQuery database of past "
        "engineering incidents and returns matching bugs with their resolutions."
    ),
    instruction=AGENT_INSTRUCTION,
    generate_content_config=types.GenerateContentConfig(
        temperature=0.0,
    ),
    tools=[find_similar_bugs],
)

app = App(
    root_agent=root_agent,
    name="app",
)
