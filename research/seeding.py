"""Make a CPU training run repeatable from its recorded seed."""

import random

import numpy as np
import torch


def seed_everything(seed, threads=None):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    if threads is not None:
        torch.set_num_threads(threads)
