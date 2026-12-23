"""No decoding. Regenerate plan.tsv from a clean pinned tree."""
import sys
import re
import zipfile
from pathlib import Path
from fetch import digest

root = Path(sys.argv[1])
# Include verification-only programs. Keep targets even where a passive
# recording may be insufficient to exercise a complete conversation.
families = set("""ac97 am230x aud avr_pdi caliper can cec dali dcf77 dmx512
dsi flexray gpib i2c jtag mdio lpc maple_bus mcs48 microwire miller morse
onewire ps2 qi sdq sent sle44xx spi swd swim tdm_audio uart usb
usb_power_delivery wiegand xy2-100 z80""".split())
aliases = {'uart/midi':'midi','uart/lin':'lin','uart/modbus':'modbus',
           'ir/rc-5':'rc5','ir/rc-6':'rc6','ir/sirc':'sirc','ir/nec':'nec',
           'rfid/em':'em4100','rfid/fk':'em4100','rfid/t55xx/t':'t55xx',
           'rfid/t55xx/em':'em4305','nonstandard':'sda2506','pjon':'pjdl',
           'sae-j1850':'vpw','avr_isp':'spi','nfc/st25':'spi','sdcard/spi':'spi',
           'display/ssd1306/ssd1306-i2c':'i2c','display/ssd1306/ssd1306-spi':'spi',
           'led/5050':'i2c','dac/ad5626':'spi','led/ws2801':'spi'}
prior = {'uart/amulet_lcd/bootup.sr','mdio/misc/clause45_pluggable_transceiver.sr',
         'uart/panasonic_pan1321/panasonic_pan1321_init.sr'}


def decision(p, path):
    family = next((v for k,v in aliases.items() if p.startswith(k)),p.split('/')[0])
    if p in prior:
        return family, 'prior use'
    if path.suffix != '.sr':
        if p.startswith('can/'):
            return family, 'select'
        if p.startswith('spi/') and path.suffix in {'.bin','.csv','.kdt','.kd1','.scana','.scl','.vcd','.sla','.usbeesuite'} and 'decode' not in p:
            return family, 'select'
        return family, 'non-session (auxiliary, analog or no receiver)'
    with zipfile.ZipFile(path) as z:
        if not any(x.startswith('logic') for x in z.namelist()):
            return family, 'analog only'
    if family not in families | set(aliases.values()):
        return family, 'no receiving program for recorded role'
    if 'can_fd/' in p:
        return family, 'no FD receiver'
    if re.search('uart/(counter|hello_world)/.*[56789][eo]1|_[5679]n1|_8o2|uart/(cyrustek|tondaj)',p):
        return family, 'no matching UART width/parity receiver'
    if re.search('cpol1|cpha1|csactivehigh|spi/(sqi|nes_gamepad|ad7920|ltc2422)|-lsb|9bit_spi',p):
        return family, 'no matching SPI target mode, word or MOSI'
    if '500khz_all' in p or re.search('rx250_idle_(500k|1_515151m|3_125m|5m|12_5m|25m)', p):
        return family, 'below 3 samples/bit'
    return family, 'select'


print('path','sha256','protocol','origin','decision','nearest_note',sep='\t')
for path in sorted(root.rglob('*')):
    p = str(path.relative_to(root))
    if p.startswith('.') or not path.is_file() or path.name in ('Makefile','NEWS'):
        continue
    note = next((x for d in path.parents if d.is_relative_to(root) and d != root
                 for x in d.glob('README*')),None)
    origin = 'unclear'
    if note:
        wording = note.read_text(errors='replace').lower()
        if re.search('analy[sz]er|captured (using|with|on|from)|logic16|saleae|oscilloscope|taken from',wording):
            origin = 'hardware'
    if re.search('synthetic|artifically_generated|lin_generated|nes_gamepad_generated|nrf24l01-test|simulated|audgen|misc/demo|can_fd/|flexray/|display/seven_segment/',p):
        origin = 'synthetic'
    family, action = decision(p,path)
    if path.name.startswith('README'):
        family, action, origin = '-', 'note', '-'
    print(p,digest(path),family,origin,action,note.relative_to(root) if note else '-',sep='\t')
