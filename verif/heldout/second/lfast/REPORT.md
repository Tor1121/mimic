# LFAST · non-blind second attempt

**Speaks part of it**. At 5 Mbit/s the judge reads three payloads each of 4, 8, 12 and 36 bytes. The headers are inferred and one additional payload loses sync.

[AN5134](https://www.nxp.com/docs/en/application-note/AN5134.pdf),
figure 2, gives those lengths. Its appendix refers to MPC574xPRM,
MPC5777CRM, MPC577xKRM, MPC5777MRM and S32V234RM for header details.
The reference manual PDF addresses tried returned 404. Independent
header verification was skipped. By trying headers against the judge
I obtained 29, 49, 69 and E9 hex for the four lengths on data channel A
with CTS set. These are decoder observations only.

The new host helper feeds the original six-instruction sender on one
machine via SPI and the store stream. With seed 5134 the judge prints
`Sync OK`, size, `Data Channel A`, `1`, every byte and `LVDS sleep mode request`.
The test also compares every bit and pad sample. Both original mutations
fail (low stop and missing payload). For `00 01 02 03` the pad check
passes but the decoder reports `Wrong Sync Value: 8101`. The payloads
are opaque. No SIPI fields or CRC were validated. The original ping
reply test still runs separately.

At 320 Mbit/s the pad would need eight changes per 40 MHz clock. It can make one.
