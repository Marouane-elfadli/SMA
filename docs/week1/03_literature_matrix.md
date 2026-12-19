# Literature Review Matrix (Week 1)

Verification status: **V** = confirmed by a web search in this session (title, authors, year, venue/DOI consistent across sources); **V\*** = confirmed but one field still to re-check on the publisher page; **S** = standard reference given in the assignment, bibliographic details from general knowledge, to re-check before submission. Nothing below is invented; unconfirmed fields are flagged in `refs/references.bib` with `VERIFY`.

| Key | Reference | Topic | What we take from it | Relevance | Status |
|---|---|---|---|---|---|
| bor2016 | M. Bor, U. Roedig, T. Voigt, J. Alonso, "Do LoRa Low-Power Wide-Area Networks Scale?", MSWiM 2016, pp. 59-67, DOI 10.1145/2988287.2989163 | Scalability, LoRaSim | Static parameters + single sink do not scale; dynamic parameter selection and multiple sinks help | Motivation, baseline | V |
| vandenabeele2017 | F. Van den Abeele, J. Haxhibeqiri, I. Moerman, J. Hoebeke, "Scalability Analysis of Large-Scale LoRaWAN Networks in ns-3", IEEE IoT J. 4(6):2186-2198, 2017 | Scalability, SF assignment strategies | Random vs fixed vs PER-based SF assignment compared on PDR | Baselines for SF allocation | V |
| croce2018 | D. Croce et al., "Impact of LoRa Imperfect Orthogonality: Analysis of Link-Level Performance", IEEE Commun. Lett. 22(4):796-799, 2018, DOI 10.1109/LCOMM.2018.2797057 | Collision model | Same-SF collisions often end in capture; inter-SF collisions can cause loss | Collision model | V |
| croce2020 | D. Croce et al., "LoRa Technology Demystified: From Link Behavior to Cell-Level Performance", IEEE TWC 19(2):822-834, 2020, DOI 10.1109/TWC.2019.2948872 | Cell capacity, collisions | Capacity model with capture and inter-SF interference; high SFs hurt most | Collision/PDR model | V |
| sorensen2019 | R. B. Sørensen et al., "Analysis of LoRaWAN Uplink with Multiple Demodulating Paths and Capture Effect", IEEE ICC 2019, DOI 10.1109/ICC.2019.8761142 | Frame success probability | Analytical FSP with capture and limited demodulators | Optional PDR refinement | V |
| hoeller2020 | A. Hoeller et al., "Performance Analysis of Single-Cell Adaptive Data Rate-Enabled LoRaWAN", IEEE WCL 9(6):911-914, 2020, DOI 10.1109/LWC.2020.2975604 | ADR analysis | Analytical outage model under ADR, optimisation of users under reliability constraint | ADR baseline | V |
| tiurlikova2018 | A. Tiurlikova, N. Stepanov, K. Mikhaylov, "Method of Assigning Spreading Factor to Improve the Scalability of the LoRaWAN Wide Area Network", ICUMT 2018, DOI 10.1109/ICUMT.2018.8631273 | SF allocation | Conventional min-energy SF assignment hurts scalability; alternative assignment | Motivates network-level view | V |
| fawaz2021 | H. Fawaz et al., "Joint Spreading Factor and Channel Assignment in Multi-Operator LoRaWAN Deployments", Sensors 21(1):162, 2021, DOI 10.3390/s21010162 | Game theory, SF + channel | Games proven to converge to pure NE; semi-/fully distributed algorithms | Closest related work | V |
| tolio2020 | A. Tolio, D. Boem, T. Marchioro, L. Badia, "Spreading Factor Allocation in LoRa Networks through a Game Theoretic Approach", IEEE ICC 2020, pp. 1-6, DOI 10.1109/ICC40277.2020.9149174 | Game theory, SF | Bayesian game for SF allocation, evaluated in ns-3 | Related work | V |
| rosenthal1973 | R. W. Rosenthal, "A Class of Games Possessing Pure-Strategy Nash Equilibria", Int. J. Game Theory 2(1):65-67, 1973, DOI 10.1007/BF01737559 | Congestion games | Every congestion game has a PNE (potential function) | Theory | V |
| monderer1996 | D. Monderer, L. Shapley, "Potential Games", Games Econ. Behav. 14(1):124-143, 1996 | Potential games | Finite improvement property, exact/ordinal potentials | Theory | S |
| koutsoupias1999 / 2009 | E. Koutsoupias, C. Papadimitriou, "Worst-case Equilibria", STACS 1999, pp. 404-413; Computer Science Review 3(2):65-69, 2009 | Price of anarchy | Ratio between worst NE and social optimum | PoA definition | V |
| jain1984 | R. Jain, D.-M. Chiu, W. Hawe, DEC-TR-301, 1984 | Fairness | Jain index definition and properties | Metric | V |
| olfati2007 | R. Olfati-Saber, J. A. Fax, R. M. Murray, Proc. IEEE 95(1):215-233, 2007 | Consensus | Consensus on networked agents | Consensus algorithm | S |
| boyd2011 | S. Boyd et al., ADMM, Found. Trends Mach. Learn. 3(1):1-122, 2011 | Distributed optimisation | ADMM as an optional coordination method | Optional | S |
| semtechan1200 | Semtech AN1200.13, LoRa Modem Designer's Guide | Time on air | Airtime formula | Energy/duty-cycle model | V (formula cross-checked on several implementations) |
| etsi300220 | ETSI EN 300 220-2 | Regulation | Sub-band duty-cycle limits (K 0.1 %, L 1 %, M 1 % per vendor summaries) | Knowledge base | V* (check version/clause) |
| lorawan103 / lorawanrp | LoRa Alliance LoRaWAN 1.0.3 and Regional Parameters | MAC and channel plan | Class A windows, EU868 plan | Architecture | S |
| mqtt311 / mqtt50 | OASIS MQTT 3.1.1 (2014) and 5.0 (2019) | Messaging | QoS, retained, LWT | MQTT design | S |

## Coverage against the topics requested

| Topic | Covered by |
|---|---|
| LoRaWAN scalability / dense deployments | bor2016, vandenabeele2017, croce2020 |
| ADR | hoeller2020, vandenabeele2017 |
| SF and channel allocation | tiurlikova2018, fawaz2021, tolio2020 |
| Collision models | croce2018, croce2020, sorensen2019 |
| Congestion / potential games, PoA | rosenthal1973, monderer1996, koutsoupias1999 |
| Multi-agent resource allocation | shoham2009 (textbook), fawaz2021 |
| Distributed consensus | olfati2007, boyd2011 |
| Duty-cycle-aware scheduling | etsi300220, semtechan1200 — **thin: needs 2-3 more peer-reviewed papers** |

## Known gaps in the literature search (to close in Week 5)

- Duty-cycle-aware scheduling papers and ADR improvements with multiple gateways.
- A peer-reviewed MQTT-based multi-agent IoT coordination reference.
- (closed in Week 3) Milchtaich, Games Econ. Behav. 13(1):111-124, 1996, DOI 10.1006/game.1996.0027, verified.
