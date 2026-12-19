# Questions pour le professeur — Sujet n°22 (LoRaWAN, jeu de congestion)

Chaque question comporte : la question en français, sa version anglaise, pourquoi elle compte, la décision technique qui en dépend, et notre **choix par défaut** si le professeur n'impose rien. Les points déjà tranchés par le sujet (langue anglaise, template IEEEtran, 8 à 10 pages, broker MQTT réel, quatre scénarios, métriques, livrables) ne sont pas redemandés.

---

## 1. Questions essentielles (à clarifier avant d'implémenter)

### E1 — Convention du prix de l'anarchie (A, G)
- **FR** : Le sujet définit PoA = max Σ Ui / Σ Ui(Nash). Doit-on prendre le **pire** équilibre de Nash (définition classique) ou un équilibre atteint par la dynamique de meilleure réponse ? Et comment traiter une utilité totale nulle ou négative (Ui = wi·PDR − c·Ei peut être < 0) ?
- **EN** : The assignment defines PoA as max welfare over welfare at Nash. Should we use the worst NE (classic definition) or the one reached by best-response dynamics, and how should we handle zero/negative total utility?
- **Pourquoi** : Sans convention, le rapport peut être négatif ou infini et la comparaison avec la littérature est faussée.
- **Décision dépendante** : définition du PoA/PoS dans le code et dans l'article ; normalisation des utilités.
- **Défaut** : PoA sur le pire NE trouvé (plusieurs initialisations) + prix de la stabilité (meilleur NE) + écart additif W_opt − W_NE ; ratio calculé sur un bien-être décalé positif.

### E2 — Nature exacte du jeu (G)
- **FR** : Le poids wi et l'énergie propre à chaque capteur rendent le jeu « à paiements spécifiques au joueur ». Doit-on démontrer l'existence d'un potentiel exact, ou accepte-t-on un potentiel ordinal / une vérification empirique de la convergence ?
- **EN** : Player-specific weights and energy make this a player-specific game. Must we prove an exact potential, or are an ordinal potential or empirical convergence evidence acceptable?
- **Pourquoi** : Le théorème de Rosenthal ne s'applique qu'aux paiements identiques entre joueurs.
- **Décision** : niveau de preuve exigé dans la section Formalisation ; choix d'une fonction de gain simplifiée si besoin.
- **Défaut** : preuve d'un potentiel exact pour une version à poids uniforme, analyse ordinale/empirique pour la version pondérée.

### E3 — Définition de la capacité par (canal, SF) (C, G)
- **FR** : Comment définit-on `capacité(canal, SF)` dans la contrainte couplante ? Seuil de charge (ex. débit maximal d'ALOHA), PDR cible, ou valeur fournie par le professeur ?
- **EN** : How should capacity(channel, SF) in the coupling constraint be defined: ALOHA throughput peak, a target PDR, or a given value?
- **Pourquoi** : Elle définit l'ensemble des stratégies admissibles et l'optimum social.
- **Décision** : contrainte du programme d'optimisation centralisé et du jeu.
- **Défaut** : capacité = charge correspondant au pic d'ALOHA (G = 1/2, soit 18,4 % du temps d'antenne) par canal et SF.

### E4 — Modèle de collision attendu (D)
- **FR** : Un modèle ALOHA par (canal, SF) suffit-il, ou faut-il inclure l'effet de capture et l'interférence entre SF (quasi-orthogonalité) ?
- **EN** : Is a per-(channel, SF) ALOHA collision model enough, or should capture and inter-SF interference be modelled?
- **Pourquoi** : Change le PDR, donc les utilités et les équilibres.
- **Décision** : fonction PDR_i(SF, canal) du simulateur.
- **Défaut** : ALOHA par (canal, SF) avec seuil de capture ; interférence inter-SF en option, activable par paramètre.

### E5 — Niveau de réalisme de la couche radio (B, J)
- **FR** : La simulation peut-elle rester purement logicielle (radio simulée, agents « jumeaux numériques »), sans matériel LoRa ni NS-3/LoRaSim ?
- **EN** : Can the simulation stay purely software (simulated radio, agents as digital twins) with no LoRa hardware nor NS-3/LoRaSim?
- **Pourquoi** : Détermine le temps de développement et la crédibilité.
- **Décision** : architecture de la couche physique simulée.
- **Défaut** : simulation Python, canal radio modélisé, agents jumeaux numériques, sans matériel.

### E6 — Rôle des agents par rapport à la radio (E)
- **FR** : Les EndDeviceAgents tournent-ils sur le capteur (irréaliste en LoRaWAN) ou côté serveur / edge, en représentant le capteur ? Qui exécute la décision `argmax Ui` ?
- **EN** : Do EndDeviceAgents run on the device or server-side as representatives? Who executes the argmax decision?
- **Pourquoi** : Un capteur LoRa ne parle pas MQTT et reçoit très peu de downlinks.
- **Décision** : diagramme de classes, flux des messages, nombre de downlinks comptés.
- **Défaut** : agents côté edge/serveur, un downlink par capteur à la fin du consensus.

### E7 — Taille des expériences avec broker réel (I, M)
- **FR** : Pour 1 000 capteurs, accepte-t-on de regrouper les agents en peu de processus (un client MQTT par agent) ou faut-il un processus par agent ? Combien de répétitions statistiques minimum ?
- **EN** : For 1,000 sensors, may we multiplex agents inside a few processes (one MQTT client each), or must each agent be a process? How many repetitions are expected?
- **Pourquoi** : Coût machine et durée des runs.
- **Décision** : mode d'exécution et nombre de graines.
- **Défaut** : un client MQTT par agent dans un pool de threads, 10 graines par configuration.

### E8 — Question de recherche optionnelle (A, M)
- **FR** : Parmi les questions 3 (densité) et 4 (messages critiques), préfère-t-on que nous traitions les deux, ou une seule en profondeur ?
- **EN** : Between RQ3 (density) and RQ4 (critical messages), do you prefer both or one in depth?
- **Pourquoi** : Barème « expérimentations » sur 3 points.
- **Décision** : plan d'expériences de la semaine 4.
- **Défaut** : les deux, la densité étant déjà couverte par l'étude d'échelle.

### E9 — Contribution scientifique attendue (A, N)
- **FR** : Quelle est l'attente en termes de nouveauté : une étude comparative bien instrumentée est-elle suffisante pour un article de master ?
- **EN** : What novelty is expected: is a well-instrumented comparative study enough for a Master's paper?
- **Pourquoi** : Positionnement dans l'état de l'art.
- **Décision** : formulation des contributions et de l'abstract.
- **Défaut** : contribution = formulation unifiée + banc d'essai MQTT reproductible + comparaison empirique.

---

## 2. Questions importantes

### I1 — Plan de canaux EU868 (C)
- **FR** : Peut-on utiliser les 3 canaux par défaut seulement, ou un plan étendu (8 canaux) ? Les sous-bandes ETSI (0,1 % / 1 % / 10 %) sont-elles à modéliser ou seulement la limite de 1 % du sujet ?
- **EN** : Default 3 channels or an extended plan (8)? Model ETSI sub-bands or only the 1 % limit?
- **Pourquoi** : Taille de l'espace de stratégies.
- **Décision** : contenu de la base de connaissances.
- **Défaut** : 3 canaux de base, 8 canaux en analyse de sensibilité, limite 1 % par défaut avec sous-bandes dans la base de connaissances.

### I2 — SF autorisés et bande passante (B)
- **FR** : SF7 à SF12 en 125 kHz, charge utile fixe (par ex. 12 à 20 octets) acceptable ?
- **EN** : SF7–SF12 at 125 kHz with a fixed payload acceptable?
- **Pourquoi** : Calcul du temps d'émission (formule Semtech).
- **Décision** : paramètres de la formule d'airtime.
- **Défaut** : 125 kHz, CR 4/5, charge utile 12 octets (alarme) et 20 octets (télémétrie), en-tête explicite, CRC actif.

### I3 — Modèle d'énergie (F)
- **FR** : Un modèle simple Ei = I_tx · V · ToA(SF) convient-il, ou faut-il inclure veille et réception ?
- **EN** : Is E_i = I_tx·V·ToA(SF) enough, or should sleep and RX be included?
- **Pourquoi** : Définit la partie coût de l'utilité.
- **Décision** : fonction Ei et valeur de c.
- **Défaut** : énergie d'émission seule, normalisée entre 0 et 1.

### I4 — Valeurs de criticité wi (F)
- **FR** : Une échelle de criticité à trois niveaux (alarme, alerte, télémétrie) vous convient-elle ?
- **EN** : Is a three-level criticality scale OK?
- **Pourquoi** : Les messages critiques doivent être réellement prioritaires (RQ4).
- **Décision** : valeurs de wi dans la base de connaissances et mécanisme de priorité (poids seul ou capacité réservée).
- **Défaut** : w = 3 (alarme), 2 (alerte), 1 (télémétrie).

### I5 — Rôle de la passerelle et du serveur de réseau (E)
- **FR** : La passerelle ne fait-elle que relayer et mesurer (statistiques), et le serveur de réseau gère-t-il l'ADR et la réponse downlink ? Faut-il plusieurs passerelles ?
- **EN** : Is the gateway just relay + stats, and the NS handles ADR/downlink? Multiple gateways?
- **Pourquoi** : Nécessaire pour la panne de passerelle (RQ2).
- **Décision** : responsabilités de GatewayAgent / NetworkServerAgent.
- **Défaut** : 3 passerelles, NS = chef d'orchestre du downlink, passerelle = relais et statistiques.

### I6 — ADR comme référence (B, M)
- **FR** : Le mécanisme ADR standard doit-il apparaître comme scénario de référence en plus des quatre scénarios imposés ?
- **EN** : Should standard ADR be added as a reference baseline?
- **Pourquoi** : Rend la comparaison plus crédible.
- **Décision** : nombre de scénarios (5 au lieu de 4).
- **Défaut** : ADR simplifié ajouté comme référence secondaire, hors barème.

### I7 — Consensus : nature de l'algorithme (H)
- **FR** : Consensus de moyenne sur les charges des canaux (Olfati-Saber) suivi d'une meilleure réponse, ou ADMM ? Critère de convergence et délai maximal ?
- **EN** : Average consensus on channel loads followed by best response, or ADMM? Convergence criterion and timeout?
- **Pourquoi** : Définit l'algorithme et la mesure « itérations jusqu'à convergence ».
- **Décision** : classe ConsensusAlgorithm.
- **Défaut** : consensus de moyenne + meilleure réponse asynchrone, tolérance ε = 1e-3, délai maximal en nombre de cycles.

### I8 — Comptage du coût de communication (H)
- **FR** : Compte-t-on séparément les messages MQTT entre agents (backhaul, peu coûteux) et les downlinks LoRa (rares) ?
- **EN** : Should MQTT agent messages and LoRa downlinks be counted separately?
- **Pourquoi** : La rareté des downlinks est la contrainte clé de RQ2.
- **Décision** : métriques de surcoût.
- **Défaut** : deux compteurs distincts.

### I9 — MQTT 3.1.1 ou 5.0 (I)
- **FR** : Peut-on utiliser MQTT 5.0 (propriétés utilisateur, reason codes) ou doit-on rester en 3.1.1 ?
- **EN** : MQTT 5.0 or 3.1.1?
- **Pourquoi** : Disponibilité des fonctions dans Mosquitto et paho.
- **Décision** : version de protocole dans la spécification.
- **Défaut** : MQTT 3.1.1 (compatible partout), notes sur 5.0 en perspective.

### I10 — Base de connaissances (K)
- **FR** : Ontologie OWL (Owlready2) ou règles Prolog (PySWIP) ? Quelle profondeur d'inférence est attendue (raisonneur, ou simple requête structurée) ?
- **EN** : OWL ontology or Prolog rules? How deep should inference be?
- **Pourquoi** : Écart de coût de mise en œuvre.
- **Décision** : technologie de la KB et livrable .owl/.pl.
- **Défaut** : ontologie OWL via Owlready2 avec requêtes Python, plus export d'un fichier de règles documenté.

### I11 — Diagrammes UML (L)
- **FR** : PlantUML avec fichiers sources convient-il ? Faut-il un diagramme de déploiement en plus ?
- **EN** : PlantUML with sources OK? A deployment diagram too?
- **Pourquoi** : Barème conception UML sur 3 points.
- **Décision** : outillage et nombre de diagrammes.
- **Défaut** : PlantUML : classes, séquence nominale, séquence d'erreur, plus un déploiement léger.

### I12 — Sécurité MQTT (bonus) (I)
- **FR** : Le bonus sécurité (TLS, ACL, authentification) doit-il être implémenté ou seulement spécifié ?
- **EN** : Implement or only specify the security bonus?
- **Pourquoi** : Temps de développement.
- **Décision** : périmètre du bonus.
- **Défaut** : spécifier (ACL et mots de passe Mosquitto fournis dans le dépôt), TLS décrit sans implémentation complète.

---

## 3. Questions optionnelles

### O1 — Collaboration et historique GitHub (O)
- **FR** : Souhaitez-vous des commits identifiables par parties du projet (modèle, simulateur, article) pour chacun des 3 membres ?
- **EN** : Do you expect commits attributable per module per member?
- **Défaut** : répartition en 3 modules, un propriétaire par module, revues croisées.

### O2 — Données réelles (J, M)
- **FR** : Existe-t-il un jeu de données de trafic ou de déploiement à utiliser (par exemple positions de capteurs) ?
- **EN** : Is there a real traffic/deployment dataset to use?
- **Défaut** : déploiement synthétique (positions aléatoires en disque, trois classes d'applications).

### O3 — Capteurs malveillants (N)
- **FR** : La section Discussion attend-elle un test expérimental sur des agents malveillants, ou seulement une analyse qualitative ?
- **EN** : Experimental test for malicious agents, or qualitative discussion?
- **Défaut** : analyse qualitative plus une expérience simple d'un agent « free rider ».

### O4 — Apprentissage par renforcement (N)
- **FR** : L'apprentissage par renforcement multi-agent reste-t-il en perspective uniquement ?
- **EN** : Is MARL future work only?
- **Défaut** : perspective uniquement.

### O5 — Longueur et répartition de l'article (N)
- **FR** : Souhaitez-vous une répartition des pages entre sections (par exemple 2 pages pour l'expérimentation) ?
- **EN** : Any expected page split by section?
- **Défaut** : Introduction 1, état de l'art 1, architecture 2, formalisation 2, expériences 2, discussion et conclusion 1,5, références 0,5.

### O6 — Soutenance (O)
- **FR** : La démonstration en direct avec le broker est-elle valorisée, ou préfère-t-on des figures pré-calculées ?
- **EN** : Live demo with the broker, or pre-computed figures?
- **Défaut** : courte démo enregistrée plus figures pré-calculées.

---

## Récapitulatif des décisions par défaut (si aucune réponse)

| Sujet | Choix |
|---|---|
| PoA | pire NE + PoS + écart additif |
| Capacité | pic ALOHA (18,4 %) |
| Collisions | ALOHA par (canal, SF) + capture |
| Canaux / SF | 3 canaux, SF7-12, 125 kHz |
| Passerelles | 3 |
| Consensus | moyenne + meilleure réponse |
| MQTT | 3.1.1, Mosquitto |
| KB | OWL (Owlready2) |
| UML | PlantUML |
| Seeds | 10 par configuration |
