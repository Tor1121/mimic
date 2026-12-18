# cJTAG · non-blind second attempt

**Speaks part of it**. All three OScan1 exchanges decode after six selection changes. The article requires seven and the decoder still fails there.

The new 28-instruction probe reads TMSC back and inverts it every five
chip clocks during each escape. This lets the host set the number of
changes explicitly. Both variants start with ten reset changes. The
[short connect](https://kb.segger.com/J-Link_cJTAG_specifics) then uses
seven for selection. Even with evenly spaced changes and a longer last
hold, the judge stays in four-wire mode and reports the same conversion
error on `0b0NoneNone`. The check expects that specific failure.

Six is a decoder diagnostic only. The round's wire check counts the
changes in each capture and checks both drivers. The test compares
every sample and output enable from the next falling edge onwards.
It gives each complete capture to the judge. At 4 MHz the diagnostic
gets OAC, EC, CP, 64 OScan1 packets and the exact 4-bit IR and 32-bit
DR values in both directions for seed 11497. Removing nTDI inversion
complements both outgoing values as expected.

The probe keeps the round's store streams and uses its 31-instruction
scripted target on another machine. No chip change resolves the count
disagreement. The article omits the command encodings for long connect.
