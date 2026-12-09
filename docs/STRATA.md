# Strata d'abord

Profil d'exploitation qui place [Strata](https://github.com/Niko1221/Strata) (licence MIT) au cœur de l'appliance. Console web :
**Modèles > Strata** (premier onglet).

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

Le plan est calculé pour la machine détectée, ou pour un profil matériel connu (« Calculer pour »). Pour une **Radeon RX 7800 XT 16 Go
avec 16 Go de RAM** et les réglages par défaut (Qwen3.6-35B-A3B UD-Q4_K_XL, contexte 32K, une requête à la fois, brouillon MTP, images désactivées) :

| Mémoire | Répartition prévue |
|---|---|
| Vidéo (16 Go) | réserve du moteur 0,8 · tampons 0,6 · poids fixes 3,0 · brouillon MTP 1,0 · cache de contexte 1,5 · **cache d'experts 9,1 Gio** |
| Système (15,5 Gio visibles) | système 1,5 · serveur Strata 1,5 · Open WebUI 1,0 · Ollama 2,0 (plafond) · **experts 6,5 Gio** · marge 3,0 |
| Experts (17,5 Gio) | 52 % sur la carte, 37 % en mémoire système, 11 % lus sur le disque |

Les experts sont classés par fréquence d'usage : la part des calculs faite sur la carte dépasse sa part des octets. Variantes calculées par la console :
deux requêtes simultanées à 16K restent recommandées ; deux requêtes à 32K ou un contexte de 64K passent en « possible » ; Q6_K et Q8_0 sont déconseillés
sur 16 Go de RAM (plus d'un tiers des experts sur le disque).

Ce sont des **prévisions** tirées de la taille des fichiers publiés et de la géométrie du modèle (`strata.py`, `MODELS`), pas des mesures.
La tâche « Mesurer le débit » (critère : au moins 25 jetons/s au décodage, 15,5 avec llama.cpp sur cette machine) tranche.

Le plan est appliqué avec des options documentées de `strata launch` : `--context`, `--kv int8`, `--parallel`, `--vision`, `--mtp`,
`--access local`, `--port 11790`, et pour le moteur `--set resident-budget-gib=N` (experts gardés en mémoire système) et
`--set STRATA_RESIDENT_HEADROOM_GIB=N` (marge). Le mode expert règle la marge, le plafond d'Ollama et le nom présenté aux applications.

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
- Le panneau « Moteur MoE » ne peut ni modifier ni supprimer le moteur Strata ; un moteur llama.cpp démarré pendant que Strata tient la carte manquerait de mémoire vidéo.
