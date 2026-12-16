"""Brainfuck for sound events: store 1 into tape cell SND_CELL + id (see sounds.py). Each block that makes sounds has its
own window EVW (hi byte 0, mid byte SND_CELL >> 8) because a copy reaches only 256 cells back."""
from sounds import SND_CELL


def setup(p, evw):
    p.setc(evw + 1, (SND_CELL >> 8) & 255)


def emit_const(p, evw, sid):
    p.clr(evw + 2); p.setc(evw + 2, (SND_CELL & 255) + sid)
    p.clr(evw + 3); p.add(evw + 3); p.store(evw)


def emit_var(p, evw, var):
    """the sound whose id is in cell var (0 = none, which only sets the unused cell SND_CELL)"""
    p.copy(var, evw + 2); p.setc(evw + 2, SND_CELL & 255)
    p.clr(evw + 3); p.add(evw + 3); p.store(evw)
