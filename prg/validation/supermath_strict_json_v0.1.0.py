#!/usr/bin/env python3
"""Strict JSON byte admission, v0.1.0. No mathematical or authority decisions."""
import json, math
VERSION = '0.1.0'

def _pairs(items):
    out = {}
    for k, v in items:
        if k in out: raise ValueError('duplicate JSON key')
        out[k] = v
    return out

def _constant(_):
    raise ValueError('nonfinite JSON number')

def _float(text):
    v = float(text)
    if not math.isfinite(v): raise ValueError('nonfinite JSON number')
    return v

def loads(raw):
    if isinstance(raw, bytes): raw = raw.decode('utf-8', errors='strict')
    if not isinstance(raw, str): raise TypeError('JSON input must be bytes or text')
    raw.encode('utf-8', errors='strict')
    obj = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)
    pending = [obj]
    while pending:
        value = pending.pop()
        if isinstance(value, str): value.encode('utf-8', errors='strict')
        elif isinstance(value, dict):
            pending.extend(value.keys()); pending.extend(value.values())
        elif isinstance(value, list): pending.extend(value)
    return obj

def read(path, max_bytes=None):
    with path.open('rb') as f:
        raw = f.read() if max_bytes is None else f.read(max_bytes+1)
    if max_bytes is not None and len(raw)>max_bytes: raise ValueError('request byte budget exceeded')
    return loads(raw)
