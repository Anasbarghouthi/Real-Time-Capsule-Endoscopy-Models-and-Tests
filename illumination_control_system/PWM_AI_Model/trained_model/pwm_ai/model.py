"""Small multi-task neural network for capsule PWM control."""

from __future__ import annotations

import torch
from torch import nn


PWM_MIN = 10.0
PWM_MAX = 90.0


class TinyPwmMlp(nn.Module):
    """25 -> 32 -> 16 -> 4 MLP with four control/quality outputs."""

    def __init__(self, input_features: int = 25) -> None:
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_features, 32),
            nn.ReLU(),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, 4),
        )

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        return self.network(inputs)


def decode_outputs(raw: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    probabilities = torch.sigmoid(raw)
    pwm = PWM_MIN + (PWM_MAX - PWM_MIN) * probabilities[:, 0]
    return pwm, probabilities[:, 1], probabilities[:, 2], probabilities[:, 3]

