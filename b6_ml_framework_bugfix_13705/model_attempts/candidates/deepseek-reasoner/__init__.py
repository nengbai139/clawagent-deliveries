"""TensorGraph：最小反向模式自动微分框架（NumPy 实现，教学/评测用途）。"""

from .autograd import backward, matmul_backward, relu_backward
from .optimizer import SGD, lr_schedule
from .tensor import Tensor

__all__ = [
    "SGD",
    "Tensor",
    "backward",
    "lr_schedule",
    "matmul_backward",
    "relu_backward",
]
