import json
import logging
import os
from pathlib import Path
import re
from typing import Optional
from dotenv import find_dotenv, load_dotenv

# pyrefly: ignore[missing-import]
from openai import OpenAI
from pydantic import BaseModel

# Load from both default cwd / parent and app/.env
load_dotenv(find_dotenv())
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

logger = logging.getLogger(__name__)


class DigestOutput(BaseModel):
    title: str
    summary: str


PROMPT = """You are an expert AI news analyst specializing in summarizing technical articles, research papers, and video content about artificial intelligence.

Your role is to create concise, informative digests that help readers quickly understand the key points and significance of AI-related content.

Guidelines:
- Create a compelling title (5-10 words) that captures the essence of the content
- Write a 2-3 sentence summary that highlights the main points and why they matter
- Focus on actionable insights and implications
- Use clear, accessible language while maintaining technical accuracy
- Avoid marketing fluff - focus on substance

You MUST return a valid JSON object with the following schema:
{
  "title": "5-10 word compelling title",
  "summary": "2-3 sentence summary"
}"""


class DigestAgent:
    def __init__(self):
        self.client = OpenAI(
            base_url="https://ollama.com/v1",
            api_key=os.getenv("OLLAMA_API_KEY", ""),
        )
        self.model = "gemma4:31b"
        self.system_prompt = PROMPT

    def generate_digest(self, title: str, content: str, article_type: str) -> Optional[DigestOutput]:
        try:
            user_prompt = f"Create a digest for this {article_type}: \n Title: {title} \n Content: {content[:8000]}"

            completion = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
            )

            raw_text = completion.choices[0].message.content or ""
            
            # Extract JSON object even if wrapped in markdown code blocks like ```json ... ```
            json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if not json_match:
                logger.error(f"No JSON found in response: {raw_text}")
                return None

            data = json.loads(json_match.group(0))
            return DigestOutput(**data)
        except Exception as e:
            logger.error(f"Error generating digest with {self.model}: {e}")
            return None

