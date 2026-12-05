"""Build the shipped matrices from reference-unit definitions using exact fractions.

Run with a new output directory. The live configuration is never overwritten.
Definition sources and model conventions are documented in README.md.
"""

import argparse
import json
from decimal import Decimal, localcontext
from fractions import Fraction as D
from pathlib import Path


def units(data):
    return [(identifier, label, D(scale))
            for identifier, label, scale in (line.split("|") for line in data.splitlines())]


def matrix_value(ratio):
    denominator = ratio.denominator
    for base in (2, 5):
        while denominator % base == 0:
            denominator //= base
    if denominator == 1:
        with localcontext() as context:
            context.prec = 256
            return Decimal(ratio.numerator) / Decimal(ratio.denominator)
    numerator = "" if ratio.numerator == 1 else f" * {ratio.numerator}"
    return f"x{numerator} / {ratio.denominator}"


def reciprocal(constant):
    if constant.denominator == 1:
        return f"{constant.numerator} / x"
    return f"{constant.numerator} / ({constant.denominator} * x)"


def category(label, color, entries, groups=(), matrix=None):
    if matrix is None:
        matrix = [
            [1 if i == j else matrix_value(source / target)
             for j, (_, _, target) in enumerate(entries)]
            for i, (_, _, source) in enumerate(entries)
        ]
    return {
        "label": label,
        "color": color,
        "units": [{"id": identifier, "label": name} for identifier, name, _ in entries],
        "matrix": matrix,
        "groups": [{"id": identifier, "label": name, "units": members.split()}
                   for identifier, name, members in groups],
    }


def plain(label, color, data, groups=()):
    return category(label, color, units(data), groups)


def write_matrix(path, catalog):
    def emit(value):
        return str(value) if isinstance(value, Decimal) else json.dumps(value, ensure_ascii=False)

    blocks = []
    for key, data in catalog.items():
        rows = ",\n".join("      [" + ", ".join(map(emit, row)) + "]" for row in data["matrix"])
        blocks.append(
            f'  {emit(key)}: {{\n'
            f'    "label": {emit(data["label"])},\n'
            f'    "color": {emit(data["color"])},\n'
            f'    "units": {emit(data["units"])},\n'
            f'    "matrix": [\n{rows}\n    ],\n'
            f'    "groups": {emit(data["groups"])}\n  }}'
        )
    text = "{\n" + ",\n".join(blocks) + "\n}\n"
    if json.loads(text, parse_float=Decimal) != catalog:
        raise ValueError("Configuration did not round-trip.")
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


foot = D('.3048')
inch = foot / 12
mile = foot * 5280
lb = D('.45359237')
gal = 231 * inch**3
imp = D('.00454609')
g = D('9.80665')
lbf = lb * g
pi=D('3.1415926535897932384626433832795028841971693993751058')
temperature=category('Temperature','orange',units("""C|Celsius (\u00b0C)|1
F|Fahrenheit (\u00b0F)|1
K|Kelvin (K)|1
R|Rankine (\u00b0R)|1"""),
    [('absolute','Absolute scales','K R')],[
    [1,'x * 9 / 5 + 32','x + 273.15','(x + 273.15) * 9 / 5'],
    ['(x - 32) * 5 / 9',1,'(x - 32) * 5 / 9 + 273.15','x + 459.67'],
    ['x - 273.15','(x - 273.15) * 9 / 5 + 32',1,'x * 9 / 5'],
    ['x * 5 / 9 - 273.15','x - 459.67','x * 5 / 9',1]])
economy_entries=units(f"""km_L|km/L|1
L_100km|L/100 km|1
mpg_US|mpg (US)|{mile/gal/1000000}
mpg_UK|mpg (Imperial)|{mile/imp/1000000}""")
economy_matrix=[]
for i,(_,_,a) in enumerate(economy_entries):
    row=[]
    for j,(_,_,b) in enumerate(economy_entries):
        row.append(1 if i==j else reciprocal(100 / (b if i == 1 else a)) if 1 in (i,j) else matrix_value(a / b))
    economy_matrix.append(row)
economy=category('Fuel Economy','pink',economy_entries,matrix=economy_matrix)
full={
'length':plain('Length','green',f'''km|Kilometre (km)|1000
m|Metre (m)|1
cm|Centimetre (cm)|.01
mm|Millimetre (mm)|.001
um|Micrometre (\u00b5m)|1e-6
nm|Nanometre (nm)|1e-9
angstrom|\u00c5ngstr\u00f6m (\u00c5)|1e-10
mi|International mile (mi)|{mile}
yd|Yard (yd)|{foot*3}
ft|Foot (ft)|{foot}
in|Inch (in)|{inch}
nmi|Nautical mile (nmi)|1852
au|Astronomical unit (au)|149597870700
ly|Light-year (Julian year)|{299792458*31557600}''',[('metric','Metric','km m cm mm um nm'),('imperial','Imperial','mi yd ft in'),('mixed','Mixed length','m ft cm in')]),
'mass':plain('Mass','blue',f'''t|Tonne (t)|1000
kg|Kilogram (kg)|1
g|Gram (g)|.001
mg|Milligram (mg)|1e-6
ug|Microgram (\u00b5g)|1e-9
ct|Metric carat (ct)|.0002
lb|Pound (lb)|{lb}
oz|Ounce (oz)|{lb/16}
st|Stone (st)|{lb*14}
ton_US|Short ton (US)|{lb*2000}
ton_UK|Long ton (Imperial)|{lb*2240}''',[('metric','Metric','t kg g mg ug'),('imperial','Avoirdupois','st lb oz')]),
'temperature':temperature,
'temperature_interval':plain('Temperature Interval','red',f"""K|Kelvin interval (K)|1
dC|Celsius degree interval (\u00b0C)|1
dF|Fahrenheit degree interval (\u00b0F)|{D(5)/9}
dR|Rankine degree interval (\u00b0R)|{D(5)/9}"""),
'area':plain('Area','green',f"""km2|km\u00b2|1e6
ha|Hectare (ha)|1e4
m2|m\u00b2|1
cm2|cm\u00b2|1e-4
mm2|mm\u00b2|1e-6
mi2|International mi\u00b2|{mile**2}
acre|International-foot acre|{43560*foot**2}
yd2|yd\u00b2|{(3*foot)**2}
ft2|ft\u00b2|{foot**2}
in2|in\u00b2|{inch**2}"""),
'volume':plain('Volume','cyan',f"""m3|m\u00b3|1
L|Litre (L)|.001
mL|Millilitre (mL)|1e-6
cm3|cm\u00b3|1e-6
uL|Microlitre (\u00b5L)|1e-9
ft3|ft\u00b3|{foot**3}
in3|in\u00b3|{inch**3}
gal_US|US liquid gallon|{gal}
qt_US|US liquid quart|{gal/4}
pt_US|US liquid pint|{gal/8}
floz_US|US fluid ounce|{gal/128}
gal_UK|Imperial gallon|{imp}
pt_UK|Imperial pint|{imp/8}
floz_UK|Imperial fluid ounce|{imp/160}
bbl_US|US petroleum barrel|{gal*42}""",[('us','US liquid measures','gal_US qt_US pt_US floz_US'),('uk','Imperial liquid measures','gal_UK pt_UK floz_UK')]),
'speed':plain('Speed','yellow',f"""m_s|m/s|1
km_h|km/h|{D(1000)/3600}
cm_s|cm/s|.01
mi_h|mph|{mile/3600}
ft_s|ft/s|{foot}
knot|Knot (kn)|{D(1852)/3600}
c|Speed of light (vacuum)|299792458"""),
'acceleration':plain('Acceleration','orange',f"""m_s2|m/s\u00b2|1
cm_s2|Gal (cm/s\u00b2)|.01
ft_s2|ft/s\u00b2|{foot}
g0|Standard gravity (g\u2080)|{g}"""),
'pressure':plain('Pressure','red',f"""Pa|Pascal (Pa)|1
hPa|hPa|100
kPa|kPa|1000
MPa|MPa|1e6
bar|Bar|1e5
mbar|Millibar|100
atm|Standard atmosphere|101325
psi|psi|{lbf/inch**2}
torr|Torr|{D(101325)/760}"""),
'energy':plain('Energy','orange',f"""J|Joule (J)|1
kJ|kJ|1000
MJ|MJ|1e6
Wh|Watt-hour (Wh)|3600
kWh|kWh|3600000
MWh|MWh|3600000000
cal_th|Thermochemical calorie|4.184
kcal_th|Thermochemical kilocalorie|4184
Btu_IT|BTU (International Table)|1055.05585262
eV|Electronvolt (eV)|1.602176634e-19
keV|keV|1.602176634e-16
MeV|MeV|1.602176634e-13
erg|Erg|1e-7
ft_lbf|Foot-pound-force|{foot*lbf}"""),
'power':plain('Power','yellow',f"""W|Watt (W)|1
mW|mW|.001
kW|kW|1000
MW|MW|1e6
GW|GW|1e9
hp_mech|Mechanical horsepower|{550*foot*lbf}
PS|Metric horsepower|{75*g}"""),
'force':plain('Force','red',f"""N|Newton (N)|1
mN|mN|.001
kN|kN|1000
MN|MN|1e6
dyn|Dyne|1e-5
lbf|Pound-force|{lbf}
kgf|Kilogram-force|{g}"""),
'angle':plain('Plane Angle','purple',f"""rad|Radian (rad)|1
mrad|Milliradian|.001
deg|Degree (\u00b0)|{pi/180}
arcmin|Arcminute (\u2032)|{pi/10800}
arcsec|Arcsecond (\u2033)|{pi/648000}
gon|Gradian (gon)|{pi/200}
rev|Revolution|{2*pi}"""),
'frequency':plain('Frequency','cyan',f"""Hz|Hertz (Hz)|1
mHz|mHz|.001
kHz|kHz|1000
MHz|MHz|1e6
GHz|GHz|1e9
THz|THz|1e12
rpm|Cycles per minute (rpm)|{D(1)/60}"""),
'density':plain('Density','blue',f"""kg_m3|kg/m\u00b3|1
g_cm3|g/cm\u00b3|1000
g_L|g/L|1
kg_L|kg/L|1000
lb_ft3|lb/ft\u00b3|{lb/foot**3}
lb_gal_US|lb/US gal|{lb/gal}
lb_gal_UK|lb/Imperial gal|{lb/imp}"""),
'fuel_economy':economy,
'volume_flow':plain('Volumetric Flow','cyan',f"""m3_s|m\u00b3/s|1
m3_h|m\u00b3/h|{D(1)/3600}
L_s|L/s|.001
L_min|L/min|{D(".001")/60}
ft3_min|ft\u00b3/min|{foot**3/60}
gal_US_min|US gal/min|{gal/60}
gal_UK_min|Imperial gal/min|{imp/60}"""),
'torque':plain('Torque','orange',f"""N_m|N\u00b7m|1
N_cm|N\u00b7cm|.01
kN_m|kN\u00b7m|1000
lbf_ft|lbf\u00b7ft|{lbf*foot}
lbf_in|lbf\u00b7in|{lbf*inch}
kgf_m|kgf\u00b7m|{g}"""),
'dynamic_viscosity':plain('Dynamic Viscosity','purple',"""Pa_s|Pa\u00b7s|1
mPa_s|mPa\u00b7s|.001
P|Poise (P)|.1
cP|Centipoise (cP)|.001"""),
'kinematic_viscosity':plain('Kinematic Viscosity','blue',"""m2_s|m\u00b2/s|1
cm2_s|cm\u00b2/s|.0001
mm2_s|mm\u00b2/s|.000001
St|Stokes (St)|.0001
cSt|Centistokes (cSt)|.000001"""),
'electric_current':plain('Electric Current','yellow',"""A|Ampere (A)|1
mA|mA|.001
uA|\u00b5A|1e-6
nA|nA|1e-9
kA|kA|1000"""),
'voltage':plain('Voltage','yellow',"""V|Volt (V)|1
mV|mV|.001
uV|\u00b5V|1e-6
kV|kV|1000
MV|MV|1e6"""),
'resistance':plain('Electrical Resistance','yellow',"""ohm|Ohm (\u03a9)|1
mohm|m\u03a9|.001
kohm|k\u03a9|1000
Mohm|M\u03a9|1e6
Gohm|G\u03a9|1e9"""),
'conductance':plain('Electrical Conductance','pink',"""S|Siemens (S)|1
mS|mS|.001
uS|\u00b5S|1e-6
nS|nS|1e-9"""),
'capacitance':plain('Capacitance','pink',"""F|Farad (F)|1
mF|mF|.001
uF|\u00b5F|1e-6
nF|nF|1e-9
pF|pF|1e-12"""),
'inductance':plain('Inductance','pink',"""H|Henry (H)|1
mH|mH|.001
uH|\u00b5H|1e-6
nH|nH|1e-9"""),
'charge':plain('Electric Charge','orange',"""C|Coulomb (C)|1
mC|mC|.001
uC|\u00b5C|1e-6
Ah|Ampere-hour (Ah)|3600
mAh|mAh|3.6
e|Elementary charge|1.602176634e-19"""),
'magnetic_flux_density':plain('Magnetic Flux Density','purple',"""T|Tesla (T)|1
mT|mT|.001
uT|\u00b5T|1e-6
G|Gauss (G)|.0001"""),
'magnetic_flux':plain('Magnetic Flux','purple',"""Wb|Weber (Wb)|1
mWb|mWb|.001
uWb|\u00b5Wb|1e-6
Mx|Maxwell (Mx)|1e-8"""),
'illuminance':plain('Illuminance','yellow',f"""lx|Lux (lx)|1
mlx|Millilux|.001
klx|Kilolux|1000
fc|Foot-candle (fc)|{1/foot**2}
ph|Phot (ph)|10000"""),
'radioactivity':plain('Radioactive Activity','purple',"""Bq|Becquerel (Bq)|1
kBq|kBq|1000
MBq|MBq|1e6
GBq|GBq|1e9
Ci|Curie (Ci)|3.7e10
mCi|mCi|3.7e7
uCi|\u00b5Ci|3.7e4"""),
'absorbed_dose':plain('Absorbed Dose','red',"""Gy|Gray (Gy)|1
mGy|mGy|.001
uGy|\u00b5Gy|1e-6
rad|Rad (absorbed dose)|.01"""),
'equivalent_dose':plain('Equivalent Dose','red',"""Sv|Sievert (Sv)|1
mSv|mSv|.001
uSv|\u00b5Sv|1e-6
rem|Rem|.01"""),
'molar_concentration':plain('Amount Concentration','green',"""mol_m3|mol/m\u00b3|1
mol_L|mol/L|1000
mmol_L|mmol/L|1
umol_L|\u00b5mol/L|.001
nmol_L|nmol/L|.000001"""),
'mass_concentration':plain('Mass Concentration','green',"""kg_m3|kg/m\u00b3|1
g_L|g/L|1
mg_L|mg/L|.001
ug_L|\u00b5g/L|.000001
mg_dL|mg/dL|.01"""),
'surface_tension':plain('Surface Tension','green',f"""N_m|N/m|1
mN_m|mN/m|.001
dyn_cm|dyn/cm|.001
lbf_in|lbf/in|{lbf/inch}"""),
'angular_velocity':plain('Angular Velocity','purple',f"""rad_s|rad/s|1
deg_s|\u00b0/s|{pi/180}
rev_s|rev/s|{2*pi}
rpm|rev/min|{2*pi/60}"""),
'wave_number':plain('Spectroscopic Wavenumber','cyan',"""m_inv|m\u207b\u00b9|1
cm_inv|cm\u207b\u00b9|100
mm_inv|mm\u207b\u00b9|1000"""),
'mass_flow':plain('Mass Flow','blue',f"""kg_s|kg/s|1
kg_h|kg/h|{D(1)/3600}
g_s|g/s|.001
t_h|t/h|{D(1000)/3600}
lb_h|lb/h|{lb/3600}
lb_min|lb/min|{lb/60}"""),
}
for rate in (False,True):
    suffix='/s' if rate else ''
    data=[('bit','bit'+suffix,1),('B','B'+suffix,8)]
    for prefixes,base in [('k M G T P E Z Y R Q'.split(),1000),('Ki Mi Gi Ti Pi Ei Zi Yi Ri Qi'.split(),1024)]:
        for i,prefix in enumerate(prefixes,1):
            for symbol, multiple in [('bit',1),('B',8)]:
                id=prefix+symbol
                data.append((id,id+suffix,base**i*multiple))
    label='Data Transfer Rate' if rate else 'Data Storage'
    groups=[('decimal','Decimal bytes','TB GB MB kB B'),('binary','Binary bytes','TiB GiB MiB KiB B')]
    full['data_transfer' if rate else 'data_storage']=category(label,'blue',[(i,l,D(n)) for i,l,n in data],groups)
def subset(c,ids,groups=None):
    offsets=[next(i for i,u in enumerate(c['units']) if u['id']==id) for id in ids.split()]
    return {**c,'units':[c['units'][i] for i in offsets],'matrix':[[c['matrix'][i][j] for j in offsets] for i in offsets],
            'groups':[g for g in c['groups'] if set(g['units'])<=set(ids.split())] if groups is None else groups}
dry={
    'length':subset(full['length'],'m cm ft in'),
    'temperature':subset(temperature,'C F K R'),
    'fuel_economy':subset(economy,'km_L L_100km mpg_US'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path, help="Directory for the two generated libraries")
    options = parser.parse_args()
    options.output_dir.mkdir(parents=True, exist_ok=True)
    targets = [(options.output_dir / "config.json", dry),
               (options.output_dir / "config_full.json", full)]
    if any(path.exists() for path, _ in targets):
        parser.error("Output already exists. Choose a fresh directory.")
    for path, catalog in targets:
        write_matrix(path, catalog)


if __name__ == "__main__":
    main()

