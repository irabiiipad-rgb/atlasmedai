# V0.5 — Orchestration et supervision locale

Prototype d'ingénierie uniquement. Entrées synthétiques, pas de diagnostic ni de données patient réelles. Les versions antérieures sont conservées.

## Ce qui fonctionne
- SCP DICOM local d'entrée (CT classique et DX/IO mono-frame, Explicit VR Little Endian), rejet des objets dérivés.
- Enregistrement persistant par Study/Series UID avec liste explicite des SOP Instance UID attendus. Une série reçue sans manifeste est conservée mais jamais traitée. Lorsqu'un manifeste valide est enregistré, le worker attend tous les SOP attendus. Aucune hypothèse de complétude basée sur une simple temporisation ou fermeture d'association.
- Le même manifeste ne crée pas de doublon. Une retransmission identique est acceptée sans écraser les données ; un même SOP UID contenant des données modifiées et un SOP non attendu sur une série enregistrée sont refusés.
- Route vers DentalSegmentator (CT) et/ou ToothSeg (option GPU), ou Caries AI (DX/IO avec vue bitewing ou periapical déclarée). La vue ne peut pas être déduite de la seule modalité DICOM. Aucun modèle n'est remplacé silencieusement par un masque fictif. Le mode CT géométrique est explicitement réservé aux tests.
- Snapshot des entrées, un seul worker sur Linux, SQLite WAL, états et journal persistent après arrêt.
- Sorties SC/SEG/SR pour CT (SEG conditionnel à l'existence d'un masque) ; SC/SR pour 2D. Le worker publie et hache les sorties avant le premier envoi.
- Retour C-STORE vers un seul SCP configuré. Échec de retour = conservation des fichiers et UID ; l'opérateur peut réessayer, ou configurer des reprises automatiques bornées. Une reprise partielle peut retransmettre un objet déjà accepté avec le même UID : pas de garantie exactement-une-fois côté PACS, ni Storage Commitment.
- Tableau de bord HTML local et API JSON de lecture seule, timeline, compteurs, erreurs, tentatives, durée. Actualisation toutes les 5 s.

## Démonstration de bout en bout
Depuis le dossier du projet et avec les dépendances des V0.2/V0.4 :
```sh
python -m pip install -r requirements.txt
# Pour les modèles réels, installer PyTorch adapté au matériel.
python -m pip install -r requirements-caries.txt
python -m pip install nnunetv2==2.6.2
python -m unittest discover -s tests -v
python demo_orchestrator.py /chemin/best.pt demo-v05
# Même scénario avec vrais poids DentalSegmentator et Caries AI :
python demo_orchestrator.py /chemin/best.pt demo-v05-real /chemin/Dataset111_453CT/nnUNetTrainer__nnUNetPlans__3d_fullres
```
La démo génère une série CT synthétique de 12 coupes et une radio synthétique, les envoie à l'entrée, vérifie la complétude, fait tourner le worker, force une panne de retour, relance l'orchestrateur sur la même base et retransmet les mêmes fichiers. Le jeu de test sans modèle CT utilise explicitement deux masques géométriques. Le jeu réel ne contient aucun patient ni résultat médical validé. Consulter test_report.json et dashboard_snapshot.html.
Les poids ne sont pas redistribués. Voir README.md, TOOTHSEG_V03.md, CARIES_V04.md pour provenance et contraintes. Lancer les tests en environnement Linux isolé ; dépendances et droits d'exploitation à contrôler.

## Lancer le service local
1. Copier config.example.json vers config.local.json et remplacer les chemins fictifs par les chemins absolus obtenus selon les docs des modèles. La destination et ses ports sont fixes : pas de choix arbitraire par l'émetteur.
2. Dans un terminal, lancer le PACS de test local :
```sh
python dental.py receive pacs-local --port 11113 --aet TEST_PACS --caller ATLAS_AI
```
3. Dans un autre terminal :
```sh
python orchestrator.py --root runtime --config config.local.json serve
```
Ouvrir http://127.0.0.1:8080 sur la machine qui exécute le service. DICOM écoute 127.0.0.1:11112.
4. Enregistrer le manifeste du dossier source **déjà terminé et intégralement disponible** à la passerelle de test :
```sh
python dental.py synthetic scanner
python orchestrator.py --root runtime register-folder scanner
python dental.py send scanner
```
Pour une radio synthétique intra-orale : générer dans un dossier distinct (python caries.py dossier/image.dcm --synthetic), enregistrer ce dossier avec --view bitewing, puis envoyer vers le même AE.
Pour une passerelle externe, `register` accepte un JSON :
```json
{"study_uid":"1.2.3","series_uid":"1.2.4","sop_uids":["1.2.5","1.2.6"]}
```
Les UIDs ci-dessus sont des exemples ; utiliser uniquement les UID exacts du dossier. Ajouter "view": "bitewing" ou "periapical" pour DX/IO. Ce signal de complétude est actuellement un CLI : l'intégration scanner/RIS/PACS réelle doit le fournir.
5. `python orchestrator.py --root runtime status` affiche la file.
6. `python orchestrator.py --root runtime retry ID_JOB` relance un échec de traitement ou retransmet un échec d'envoi. Les reprises automatiques d'envoi sont facultatives, avec délai et plafond. Un redémarrage rend les calculs interrompus explicitement réessayables ; pas de reprise d'un calcul à mi-chemin.

## Limites
- Localhost seul, un seul tenant, une destination, aucune authentification forte, TLS, gestion des droits, haute disponibilité, confinement du modèle ou intégration cloud. Le dashboard en lecture seule n'est pas un système d'authentification. Les données restent volontairement synthétiques. La base et les fichiers bruts ne sont pas un stockage médical sécurisé ; aucune politique de rétention.
- Pas de déclenchement C-STORE générique sans manifeste fiable : un scanner doit fournir le signal de complétude ou une passerelle doit le construire à la fin de l'examen. Ni MPPS, ni Storage Commitment, ni DICOMweb intégrés. Pas de prise en charge Enhanced CT/propriétaire ni de compression.
- ToothSeg est raccordé à la route optionnelle GPU, mais l'inférence complète et sa fusion réelle restent non validées. Les modèles 2D et 3D ne s'alignent pas automatiquement. Pas de détection caries 3D ni de plan thérapeutique automatique.
- Retour testé sur SCP local, pas un PACS commercial, pas Orthanc ni OHIF. Un succès C-STORE n'est pas une garantie d'affichage ou d'archivage permanent. Les signaux de réception et le tableau de bord ne constituent pas une validation clinique.
- Aucun achat ni déploiement externe. Contacter les fournisseurs pour les droits des poids et des runtimes, valider la sécurité et la conformité avant toute utilisation médicale.

## Résultats vérifiés dans cet environnement
17 tests unitaires/intégration réussis. Deux exécutions complètes du scénario de reprise : la première avec CT géométrique et Caries AI réel ; la seconde avec DentalSegmentator et Caries AI réels, sur données synthétiques uniquement. Les 16 objets générés (14 CT, 2 radio 2D) ont été acceptés par le Storage SCP de test, après une première tentative en échec, sans nouvelle inférence ni modification des UID. Temps du worker pour le second scénario : CT 32,161 s, radio 2,157 s (CPU ; préparation, inférence et génération des objets inclus, hors transfert ; aucune extrapolation à un dossier réel). Le modèle caries n'a renvoyé aucune détection sur l'entrée fictive. Le dashboard et l'API ont été vérifiés par HTTP ; un aperçu HTML statique du test est fourni. Le navigateur Chromium de l'environnement n'a pas pu démarrer pour le contrôle visuel.
