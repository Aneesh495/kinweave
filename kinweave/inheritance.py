"""Gene dropping on illustrative chromosomes with a uniform crossover process."""

from dataclasses import dataclass
from math import isfinite
from random import Random

# Approximate teaching lengths, in Morgans. No genetic map is used.
LENGTHS = (2.8, 2.7, 2.2, 2.1, 2.0, 1.9, 1.8, 1.7, 1.6, 1.7, 1.6,
           1.7, 1.3, 1.2, 1.3, 1.3, 1.3, 1.2, 1.15, 1.05, .65, .75)
Mosaic = tuple[tuple[float, int], ...]
Chromosome = tuple[Mosaic, Mosaic]
Genome = tuple[Chromosome, ...]


@dataclass(frozen=True, slots=True)
class Summary:
    total_cm: float
    longest_cm: float
    count: int


def validate_length(length: float) -> None:
    if not isfinite(length) or length <= 0:
        raise ValueError("Chromosome length must be finite and positive")


def validate_chromosome(chromosome: Chromosome, length: float) -> None:
    validate_length(length)
    if len(chromosome) != 2:
        raise ValueError("Chromosome must contain two haplotypes")
    for hap in chromosome:
        if not hap or hap[0][0] != 0:
            raise ValueError("Haplotype must begin at coordinate zero")
        previous = -1.
        for coordinate, _ in hap:
            if not isfinite(coordinate) or not previous < coordinate < length:
                raise ValueError("Haplotype coordinates must be finite and strictly ordered")
            previous = coordinate


def meiosis(chromosome: Chromosome, length: float, rng: Random) -> Mosaic:
    validate_length(length)
    crossovers = []
    switch = rng.expovariate(1)
    while switch < length:
        crossovers.append(switch)
        switch += rng.expovariate(1)
    return transmit(chromosome, length, rng.randrange(2), crossovers)


def transmit(chromosome: Chromosome, length: float, chosen: int, crossovers: list[float]) -> Mosaic:
    validate_chromosome(chromosome, length)
    if type(chosen) is not int or chosen not in (0, 1):
        raise ValueError("Initial haplotype must be 0 or 1")
    result = []
    offsets = [0, 0]
    start = 0.
    for stop in [*crossovers, length]:
        if not start < stop <= length:
            raise ValueError("Crossover coordinates must be ordered inside the chromosome")
        haplotype = chromosome[chosen]
        i = offsets[chosen]
        while i + 1 < len(haplotype) and haplotype[i + 1][0] <= start:
            i += 1
        first_tag = haplotype[i][1]
        if not result or result[-1][1] != first_tag:
            result.append((start, first_tag))
        while i + 1 < len(haplotype) and haplotype[i + 1][0] < stop:
            i += 1
            if result[-1][1] != haplotype[i][1]:
                result.append(haplotype[i])
        offsets[chosen] = i
        chosen = 1 - chosen
        start = stop
    return tuple(result)


def genomes(parents: list[tuple[int, ...]], rng: Random, lengths=LENGTHS) -> list[Genome]:
    lengths = tuple(lengths)
    for length in lengths:
        validate_length(length)
    if any(len(source) > 2 or any(type(p) is not int or not 0 <= p < i for p in source)
           or len(set(source)) != len(source) for i, source in enumerate(parents)):
        raise ValueError("Distinct integer parent IDs must precede children")
    population = []
    for person, sources in enumerate(parents):
        tracks = []
        for c, length in enumerate(lengths):
            haps = [meiosis(population[parent][c], length, rng) for parent in sources]
            haps.extend(((0., 2 * person + slot),) for slot in range(len(sources), 2))
            tracks.append((haps[0], haps[1]))
        population.append(tuple(tracks))
    return population


def segment_spans(a: Chromosome, b: Chromosome, length: float):
    validate_chromosome(a, length)
    validate_chromosome(b, length)
    haps = (*a, *b)
    positions = [0, 0, 0, 0]
    start = 0.
    opened = None
    while start < length:
        ends = [hap[i + 1][0] if i + 1 < len(hap) else length for hap, i in zip(haps, positions)]
        stop = min(ends)
        tags = [hap[i][1] for hap, i in zip(haps, positions)]
        sharing = tags[0] in tags[2:] or tags[1] in tags[2:]
        if sharing and opened is None:
            opened = start
        elif not sharing and opened is not None:
            yield start - opened
            opened = None
        for i, end in enumerate(ends):
            if end == stop and end < length:
                positions[i] += 1
        start = stop
    if opened is not None:
        yield length - opened


def summarize(a: Genome, b: Genome, threshold_cm=7., lengths=LENGTHS) -> Summary:
    if not 0 <= threshold_cm <= 100 or len(a) != len(b) or len(a) != len(lengths):
        raise ValueError("Invalid sharing summary parameters")
    spans = [length * 100 for x, y, cm in zip(a, b, lengths)
             for length in segment_spans(x, y, cm) if length * 100 >= threshold_cm]
    return Summary(round(sum(spans), 6), round(max(spans, default=0.), 6), len(spans))
