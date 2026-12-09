"""Maximum assembly envelopes in footprint-local X, Y and height (mm), before assembly allowance."""
import csv
from functools import lru_cache

import hardware_design as design


@lru_cache(maxsize=1)
def purchased_envelopes():
    by_ref = {}
    with (design.ROOT / 'FAB/sources/purchasing.csv').open(newline='', encoding='utf-8') as source:
        for row in csv.DictReader(source):
            limits = [row[col] for col in ('Max length mm', 'Max width mm', 'Max height mm')]
            if any(limits):
                size = tuple(float(value) for value in limits)
                footprints = {fp.rsplit(':', 1)[-1] for fp in row['Footprints'].split('|')}
                for ref in row['Designators'].split(','):
                    by_ref[ref.strip()] = (footprints, size)
    return by_ref


def envelope(ref, footprint):
    purchased = purchased_envelopes().get(ref)
    if purchased and footprint in purchased[0]:
        return purchased[1]
    # Earlier checked-in KiCad releases used these two alternate footprints.
    # Their former review envelopes allow a historical copper comparison without
    # substituting today's dimensions for the component fitted to those boards.
    historical = {('C2', 'C_0805_2012Metric'): (2.10, 1.40, 1.45),
                  ('Y1', 'Crystal_SMD_3225-4Pin_3.2x2.5mm'): (3.30, 2.60, .85)}
    try:
        return historical[ref, footprint]
    except KeyError:
        raise ValueError(f'No purchased package envelope for {ref} ({footprint})') from None
