"""Randomize the order of blocks and the arm order within each matched seed."""
import random


def schedule(workflows, agents, arms, seeds, seed):
    rng = random.Random(seed)
    blocks = [(name, agent, idx, number) for name in workflows for agent in agents
              for idx, number in enumerate(seeds, 1)]
    rng.shuffle(blocks)
    cells = []
    for name, agent, idx, number in blocks:
        choices = [a for a in workflows[name]["arms"] if arms is None or a in arms]
        rng.shuffle(choices)
        for arm in choices:
            cells.append(dict(workflow=name, agent=agent, trial=idx, seed=number, arm=arm, attempt=1))
    return cells
