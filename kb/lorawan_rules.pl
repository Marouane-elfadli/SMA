% LoRaWAN-MAS knowledge base (Prolog export of the OWL ontology).
% Regulatory values marked VERIFY in docs/design/knowledge_base.md.

% subband(Name, FminMHz, FmaxMHz, DutyCycle).
subband(k, 863.0, 865.0, 0.001).
subband(l, 865.0, 868.0, 0.01).
subband(m, 868.0, 868.6, 0.01).
subband(n, 868.7, 869.2, 0.001).
subband(p, 869.4, 869.65, 0.1).
subband(q, 869.7, 870.0, 0.01).

% channel(Index, FrequencyMHz, SubBand).
channel(0, 868.1, m).
channel(1, 868.3, m).
channel(2, 868.5, m).
channel(3, 867.1, l).
channel(4, 867.3, l).
channel(5, 867.5, l).
channel(6, 867.7, l).
channel(7, 867.9, l).

% sf(Value, SensitivityDbm, MaxRangeKm).
sf(7, -123.0, 1.7113).
sf(8, -126.0, 2.1544).
sf(9, -129.0, 2.7123).
sf(10, -132.0, 3.4145).
sf(11, -134.5, 4.1368).
sf(12, -137.0, 5.0119).

% app(Class, Weight, PayloadBytes, PeriodSeconds, Critical).
app(alarm, 3.0, 12, 300.0, true).
app(alert, 2.0, 16, 120.0, false).
app(telemetry, 1.0, 20, 600.0, false).

% capacity(Channel, SF, OfferedLoad): uniform 0.5.
capacity(_, _, 0.5).

% Rules
duty_limit(Ch, L) :- channel(Ch, _, B), subband(B, _, _, L).
weight(App, W) :- app(App, W, _, _, _).
higher_priority(A, B) :- app(A, WA, _, _, _), app(B, WB, _, _, _), WA > WB.
% toa/3 (Semtech AN1200.13) is provided by the simulator; duty_ok uses it.
duty_ok(App, Ch, SF, Toa) :- app(App, _, _, T, _), duty_limit(Ch, L), Toa / T =< L.
allowed(App, SFmin, Ch, SF, Toa) :- sf(SF, _, _), SF >= SFmin, duty_ok(App, Ch, SF, Toa).
