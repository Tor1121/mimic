"""What the host port's spike filter can and cannot do, by trying every case.

The filter's rule (src/mimic_spi.v, `sck_now` and `csn_now`): the level the
port works with becomes the newest sample when the sample before it agrees,
and otherwise stays what it was. This file takes that rule alone, as three
lines of Python, and runs it over every sequence of samples of a given
length: every clean signal whose levels last at least so many samples, with
every pattern of bad samples (a spike is a sample that shows the wrong
level) that keeps a given distance between any two.

It exists because the page once said that a spike shorter than a clock
"changes nothing". A review found a case where it does (test/filter_frames.py
has it through the pins). What is true, and what docs/registers.md now says:

  1. a spike never makes an edge, as long as no two bad samples are in a row;
  2. a level is seen when it holds two clean samples in a row: always, if
     it is four samples long (five clocks) and bad samples are three apart;
  3. a shorter level can be lost: three samples with the middle one bad.

The last test is the filter that was not chosen, the majority of the last
three samples. It keeps the short level of point 3 and pays for it with
edges that were never there."""
N = 13          # samples in a sequence


def two_in_a_row(samples):
    out, level = [], 0
    for i, s in enumerate(samples):
        if i and s == samples[i - 1]:
            level = s
        out.append(level)
    return out


def majority_of_three(samples):
    return [int(sum(samples[max(0, i - 2):i + 1]) >= 2) for i in range(len(samples))]


def levels(samples):
    out = [samples[0]]
    for s in samples[1:]:
        if s != out[-1]:
            out.append(s)
    return out


def clean_signals(shortest):
    """Every signal of N samples that starts low for four samples and whose
    levels each last `shortest` to `shortest` + 2 samples."""
    found = set()

    def grow(signal, level):
        if len(signal) >= N:
            found.add(tuple(signal[:N]))
            return
        for length in range(shortest, shortest + 3):
            grow(signal + [level] * length, 1 - level)
    grow([0] * 4, 1)
    return sorted(found)


def bad_samples(apart, i=0, last=-99):
    """Every choice of bad samples among N with any two at least `apart` apart."""
    if i >= N:
        yield ()
        return
    for rest in bad_samples(apart, i + 1, last):
        yield (0,) + rest
    if i - last >= apart:
        for rest in bad_samples(apart, i + 1, i):
            yield (1,) + rest


def outcome(rule, shortest, apart):
    """(cases, levels lost, edges invented) over every signal and every
    pattern of bad samples; four clean samples follow each sequence so
    that its last level can be judged."""
    cases = lost = invented = 0
    for clean in clean_signals(shortest):
        want = levels(list(clean) + [clean[-1]] * 4)
        for bad in bad_samples(apart):
            seen = levels(rule([c ^ b for c, b in zip(clean, bad)] + [clean[-1]] * 4))
            cases += 1
            lost += len(seen) < len(want)
            invented += len(seen) > len(want)
    return cases, lost, invented


def test_a_spike_never_makes_an_edge():
    for shortest in (2, 3, 4, 5):
        cases, _, invented = outcome(two_in_a_row, shortest, apart=2)
        assert cases > 1000 and invented == 0


def test_a_level_of_four_samples_is_always_seen():
    for shortest in (4, 5):
        cases, lost, invented = outcome(two_in_a_row, shortest, apart=3)
        assert cases > 500 and (lost, invented) == (0, 0)


def test_a_level_of_three_samples_can_be_lost():
    assert levels(two_in_a_row([0, 0, 0, 1, 0, 1, 0, 0, 0])) == [0]       # high for three, the middle one bad
    assert levels(two_in_a_row([0, 0, 0, 1, 1, 0, 1, 0, 0, 0])) == [0, 1, 0]   # the same with four: seen
    cases, lost, invented = outcome(two_in_a_row, 3, apart=4)
    assert lost > 0 and invented == 0
    # and so can a longer one, if every second sample of it is bad
    assert levels(two_in_a_row([0, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0])) == [0]


def test_the_majority_of_three_keeps_that_level_and_invents_edges():
    """The other filter: it sees the three-sample level with a bad middle
    sample, and is right in every case when bad samples are four apart.
    At three apart it makes edges that are not there (a bad sample two
    before a real edge and another just after it: one rise becomes
    three edges), and a clock edge that is not there is a bit too many."""
    assert levels(majority_of_three([0, 0, 0, 1, 0, 1, 0, 0, 0])) == [0, 1, 0]
    assert outcome(majority_of_three, 3, apart=4)[1:] == (0, 0)
    assert levels(majority_of_three([0, 0, 1, 0, 1, 0, 1, 1, 1])) == [0, 1, 0, 1]
    assert levels(two_in_a_row([0, 0, 1, 0, 1, 0, 1, 1, 1])) == [0, 1]
    for shortest in (3, 4, 5):
        assert outcome(majority_of_three, shortest, apart=3)[2] > 0
        assert outcome(two_in_a_row, shortest, apart=3)[2] == 0
