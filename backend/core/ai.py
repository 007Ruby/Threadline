"""One interface for the AI service. Code depends on AIProvider, never on a vendor's library.

That keeps tests offline (FakeProvider) and makes changing provider a one-file job.
"""
import hashlib
import math
import re
from typing import Protocol

from django.conf import settings

# Must match the vector columns in the database.
EMBEDDING_DIMENSIONS = 1536


class AINotConfigured(Exception):
    pass


class AIServiceError(Exception):
    """The AI service failed or timed out. Callers show a retry message instead of a crash."""


class AIProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def complete(self, instructions: str, input: str) -> str: ...

    def read_image(self, image: bytes, instructions: str, mime: str = "image/png") -> str: ...


class OpenAIProvider:
    BATCH_SIZE = 64

    def __init__(self, api_key, chat_model, embedding_model):
        from openai import OpenAI  # Imported here so tests never need the library or a key.

        self.client = OpenAI(api_key=api_key)
        self.chat_model = chat_model
        self.embedding_model = embedding_model

    def embed(self, texts):
        from openai import OpenAIError

        vectors = []
        try:
            for start in range(0, len(texts), self.BATCH_SIZE):
                response = self.client.embeddings.create(
                    model=self.embedding_model,
                    input=texts[start : start + self.BATCH_SIZE],
                    # Fixed size, so a larger embedding model still fits the existing column.
                    dimensions=EMBEDDING_DIMENSIONS,
                )
                vectors.extend(item.embedding for item in response.data)
        except OpenAIError as error:
            raise AIServiceError(str(error)) from error
        return vectors

    def complete(self, instructions, input):
        from openai import OpenAIError

        try:
            response = self.client.responses.create(model=self.chat_model, instructions=instructions, input=input)
        except OpenAIError as error:
            raise AIServiceError(str(error)) from error
        return response.output_text

    def read_image(self, image, instructions, mime="image/png"):
        """Read the text in a page image, for scanned letters with no text layer."""
        import base64

        from openai import OpenAIError

        url = f"data:{mime};base64," + base64.b64encode(image).decode()
        content = [{"type": "input_text", "text": instructions}, {"type": "input_image", "image_url": url}]
        try:
            response = self.client.responses.create(model=self.chat_model, input=[{"role": "user", "content": content}])
        except OpenAIError as error:
            raise AIServiceError(str(error)) from error
        return response.output_text


class FakeProvider:
    """Offline stand-in for tests. Embeddings reflect shared words, so similarity still works."""

    last_call = None

    def embed(self, texts):
        return [self._vector(text) for text in texts]

    def complete(self, instructions, input):
        FakeProvider.last_call = {"instructions": instructions, "input": input}
        return "Fake answer."

    def read_image(self, image, instructions, mime="image/png"):
        return "Fake text read from a scanned page."

    @staticmethod
    def _vector(text):
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.sha1(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS] += 1.0
        length = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / length for value in vector]


def get_provider() -> AIProvider:
    if settings.AI_PROVIDER == "fake":
        return FakeProvider()
    if not settings.OPENAI_API_KEY:
        raise AINotConfigured("Add OPENAI_API_KEY to backend/.env to use the chatbot.")
    return OpenAIProvider(settings.OPENAI_API_KEY, settings.OPENAI_CHAT_MODEL, settings.OPENAI_EMBEDDING_MODEL)
