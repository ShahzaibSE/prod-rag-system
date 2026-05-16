from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationConfig:
    temperature: float = 0.0
    top_p: float = 1.0
    seed: int | None = 42
    max_input_tokens: int = 4000
    max_output_tokens: int = 1000
    strict_schema_validation: bool = True
    reject_malformed_output: bool = True
    max_generation_retries: int = 2


GENERATION_CONFIG = GenerationConfig()
