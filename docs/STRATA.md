# Strata d'abord

Profil d'exploitation qui place [Strata](https://github.com/Niko1221/Strata) (licence MIT) au cœur de l'appliance. Console web :
**Performance > Strata** (onglet « Plan mémoire et profil » ; la vue d'ensemble dit d'abord si Strata est viable sur la machine).

## Le paradigme

| | Sans le profil | Avec le profil « Strata d'abord » |
|---|---|---|
| Carte graphique | Ollama (et les moteurs llama.cpp) | Réservée à Strata |
| Modèle Qwen3 des applications | Servi par Ollama, ou par un moteur llama.cpp quand il ne tient pas sur la carte | Servi par Strata : les experts les plus utilisés restent sur la carte, les autres en mémoire système, une petite part est lue sur le disque |
| Ollama | Tous les modèles | Annexe sur le processeur (`ROCR_VISIBLE_DEVICES=-1`…), un modèle à la fois, mémoire plafonnée (`MemoryMax`) : embeddings de la base de documents, petits modèles |
| Applications, Open WebUI | Adresse et clés du routeur | Inchangées : le routeur envoie à Strata les demandes du modèle présenté (`qwen3.6:35b-a3b` par défaut) |

Strata est un moteur de plus dans la table des moteurs (`/etc/ollamabuntu/engines.json`, source `strata`) : clés d'API, politique d'usage,
plafonds, journal des requêtes et répartition s'appliquent comme aux autres modèles.

## Plan mémoire

Le plan est calculé pour la machine détectée, ou pour un profil matériel connu (« Calculer pour »).

**Ce que le moteur de Qwen3.6 exige de la mémoire système.** Dès que les experts ne tiennent pas tous sur la carte, Strata garde en mémoire
système une copie de **tous** les experts (17,5 Gio pour UD-Q4_K_XL) ; la carte en garde les plus utilisés. Il n'existe pas de mode « une part
lue sur le disque » pour ce moteur : il ignore `resident-budget-gib` (« not an option of this engine ») et, quand la copie ne tient pas, le
chargement reste bloqué jusqu'au délai de 10 minutes. Cela a été **mesuré sur une RX 7800 XT 16 Go avec 15 Go de RAM** : le service échoue au
chargement. Cette configuration est donc affichée « non viable » et l'activation est refusée.

Pour une carte de 16 Go avec **32 Go de RAM** et les réglages par défaut (UD-Q4_K_XL, contexte 32K, une requête, brouillon MTP, images désactivées) :

| Mémoire | Répartition prévue |
|---|---|
| Vidéo (16 Go) | réserve du moteur 0,8 · tampons 0,6 · poids fixes 3,0 · brouillon MTP 1,0 · cache de contexte 1,5 · **cache d'experts 9,1 Gio** |
| Système | système 1,5 · serveur Strata 1,5 · Open WebUI 1,0 · Ollama 2,0 (plafond) · **copie des experts 17,5 Gio** · marge 3,0 |

Ce sont des **prévisions** tirées de la taille des fichiers publiés et de la géométrie du modèle (`strata.py`, `MODELS`), pas des mesures.
La tâche « Mesurer le débit » (référence : 15,5 jetons/s avec llama.cpp sur la RX 7800 XT) tranche.

Le plan est appliqué avec des options documentées de `strata launch` : `--context`, `--parallel`, `--vision`, `--mtp`, `--access local`,
`--port 11790` et `--set STRATA_RESIDENT_HEADROOM_GIB=N` (marge). Le format du cache (`--kv`) n'est pas imposé : ce moteur garde fp32.
Le mode expert règle la marge, le plafond d'Ollama et le nom présenté aux applications.

Les modèles de Strata sont stockés sous `/var/lib/ollamabuntu/strata/home/models` : Strata refuse tout dossier sous `/var/lib` hors du dossier
personnel du compte qui le lance (« system folder »).

## Mise en route

1. **Vérifier la machine** (lecture seule).
2. **Installer** : « Commande officielle » remplit la commande du README de Strata ; elle s'exécute sous le compte de service `strata`, jamais root.
3. **Préparer le modèle** : Strata télécharge son moteur pour la carte et le modèle (environ 23 Go pour UD-Q4_K_XL), le démarre une fois avec le plan, puis l'arrête.
4. **Activer le profil** : écrit `/etc/ollamabuntu/strata.env`, l'annexe Ollama (`/etc/ollamabuntu/ollama-strata.env`,
   `/etc/systemd/system/ollama.service.d/50-strata.conf`), ajoute l'entrée `strata` à la table des moteurs, relance Ollama sur le processeur,
   puis démarre `ollamabuntu-strata.service` (chargement : une à trois minutes).
5. **Mesurer le débit** : Strata, puis le moteur llama.cpp actuel pour la référence.

« Désactiver » retire ces fichiers et l'entrée du moteur : Ollama reprend la carte. Les réglages sont conservés.

## Services

| Service | Rôle |
|---|---|
| `ollamabuntu-strata.service` | Compte `strata` (groupes `render`, `video`) ; `strata launch --no-tui` rend la main quand le modèle est servi, le service reste actif. Absent tant que le profil n'est pas activé (`ConditionPathExists`). |
| `ollamabuntu-llama@strata.service` | Démon des moteurs : présente Strata au routeur (API Ollama traduite vers l'API compatible OpenAI de Strata), attend `/health`, décharge Ollama avant le premier envoi. Il ne lance ni n'arrête Strata. |

Strata n'écoute que sur 127.0.0.1:11790 ; le démon sur 127.0.0.1:11690. Au démarrage de la console, un profil actif dont l'annexe Ollama
manque (sauvegarde restaurée) est rétabli.

## Limites

- Rien de ceci n'a tourné sur une Radeon RX 7800 XT réelle : les essais utilisent un faux serveur compatible OpenAI. Le débit réel reste à mesurer.
- Le programme d'installation de Strata n'a pas été exécuté sur l'appliance ; s'il demande des paquets système, la tâche « Installer » le dira.
- Les tailles du catalogue sont des estimations ; si Strata choisit un autre placement au démarrage, son journal (`journalctl -u ollamabuntu-strata`) l'indique.
- L'écran llama.cpp ne peut ni modifier ni supprimer le moteur Strata ; un moteur llama.cpp démarré pendant que Strata tient la carte manquerait de mémoire vidéo.
