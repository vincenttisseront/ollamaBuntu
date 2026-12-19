# Assistant de bascule (Performance > Assistant de bascule, switch.py) : besoin, comparaison des moteurs (Ollama, llama.cpp, Strata, vLLM),
# limites, effets sur Open WebUI, étapes de la bascule ; carte « Tâches de fond » d'Open WebUI.
import re


def pat(fr, en):
    """Modèle à partir d'une phrase à variables : %d (entier), %n (nombre à virgule), %s (texte libre). Les variables sont {1}, {2}... dans l'ordre."""
    esc = lambda s: re.sub(r"([.^$*+?{}\[\]\\|()])", r"\\\1", s)
    rx = "".join({"%d": r"(\d+)", "%n": r"([\d.,]+)", "%s": r"(.+)"}.get(p, esc(p.replace("%%", "%"))) for p in re.split(r"(%d|%n|%s)", fr))
    return (rx, en)


E = {
# --- écran et étapes
"Assistant de bascule": "Engine switch assistant",
"Avant de changer de moteur pour un modèle : le débit que vous obtiendrez, ce que vous perdrez, et ce que cela change pour Open WebUI.":
    "Before changing the engine of a model: the throughput you will get, what you will lose, and what it changes for Open WebUI.",
"Étapes de l'assistant": "Assistant steps",
"Chargement...": "Loading...",
"Besoin": "Need",
"Comparaison": "Comparison",
"Bascule": "Switch",
"Vérification": "Check",
# --- étape 1 : besoin
"Aucun modèle à comparer": "No model to compare",
"Aucun modèle de conversation n'est installé dans Ollama. Installez-en un, puis revenez ici.": "No chat model is installed in Ollama. Install one, then come back here.",
"À quoi sert ce modèle ?": "What is this model used for?",
"Conversation": "Chat",
"Une ou deux personnes discutent dans Open WebUI ou le Chat de la console.": "One or two people chat in Open WebUI or in the console Chat.",
"Développement et agents": "Development and agents",
"Outils, longues consignes et gros fichiers : le contexte compte plus que le nombre de personnes.": "Tools, long instructions and large files: context matters more than the number of people.",
"Questions sur une base de documents : des extraits sont ajoutés à chaque demande.": "Questions on a document base: excerpts are added to each request.",
"Applications": "Applications",
"Plusieurs applications appellent le serveur en même temps avec leurs clés d'API.": "Several applications call the server at the same time with their API keys.",
"Contexte par requête": "Context per request",
"Ce besoin demande aussi": "This need also requires",
"Outils et plugins (Open WebUI, agents)": "Tools and plugins (Open WebUI, agents)",
"Lecture d'images": "Image reading",
"Base de documents (embeddings)": "Document base (embeddings)",
"Comparer les moteurs": "Compare the engines",
"à experts": "mixture of experts",
# --- étape 2 : comparaison
"Modifier le besoin": "Change the need",
"Outils et plugins": "Tools and plugins",
"Couvre le besoin": "Covers the need",
"Avec réserves": "With reservations",
"Impossible ici": "Not possible here",
"Non intégré": "Not integrated",
"Conseillé": "Recommended",
"Bloquant": "Blocking",
"À savoir": "Good to know",
"Note": "Note",
"Ne fonctionne plus": "No longer works",
"À vérifier": "To check",
"Fonctionne": "Works",
"Limites": "Limits",
"fourchette estimée, non mesurée": "estimated range, not measured",
"débit non estimé": "throughput not estimated",
"Mesuré sur 7 jours": "Measured over 7 days",
"Chargement à froid": "Cold load",
"rapide": "fast",
"confortable": "comfortable",
"lente": "slow",
"très lente": "very slow",
"ralenti par les experts en mémoire système": "slowed by the experts kept in system memory",
"lent : une partie du modèle est sur le processeur": "slow: part of the model is on the processor",
"Ouvrir l'écran": "Open the screen",
"Évaluation seule : rien à mettre en place.": "Evaluation only: nothing to set up.",
"Déjà en place avec ces réglages.": "Already in place with these settings.",
"Ne peut pas être mis en place pour ce besoin.": "Cannot be set up for this need.",
"Les débits sont des estimations tirées de la taille du modèle et des débits mémoire de ce serveur ; la mesure s'affiche à côté dès qu'un moteur a servi le modèle. Rien n'est modifié avant l'étape « Bascule ».":
    "Throughputs are estimates drawn from the model size and this server's memory bandwidths; the measurement is shown next to them as soon as an engine has served the model. Nothing is changed before the \"Switch\" step.",
"Verdict": "Verdict",
"Moteur": "Engine",
"Débit (jetons/s)": "Throughput (tokens/s)",
"Débit cumulé (jetons/s)": "Total throughput (tokens/s)",
"Débit estimé": "Estimated throughput",
"ralenti": "slowed",
"lent": "slow",
"Les moteurs comparés pour ce besoin ; choisissez une ligne pour voir sa fiche.": "The engines compared for this need; pick a row to see its sheet.",
"Débits estimés d'après la taille du modèle et les débits mémoire de ce serveur. Rien n'est modifié avant l'étape « Bascule ».":
    "Throughputs estimated from the model size and this server's memory bandwidths. Nothing is changed before the \"Switch\" step.",
"Moteurs et tâches": "Engines and tasks",
"Accès": "Access",
# --- étape 3 : bascule
"À faire avant": "To do first",
"Revenez ensuite ici : la comparaison sera refaite avec ce qui est installé.": "Then come back here: the comparison will be redone with what is installed.",
"Ce qui sera fait": "What will be done",
"Réglages retenus pour ce serveur": "Settings chosen for this server",
"Débit attendu": "Expected throughput",
"Mesuré aujourd'hui": "Measured today",
"Ce que vous acceptez": "What you accept",
"Débit estimé avec ces réglages": "Estimated throughput with these settings",
"Bascule en cours...": "Switching...",
"Revenir à la comparaison": "Back to the comparison",
# --- étape 4 : vérification
"Une estimation ne vaut que confirmée. Mesurez le débit réel : le premier passage charge le modèle, les suivants donnent le débit. Performance > Optimisation affiche ensuite l'écart entre l'estimation et la mesure.":
    "An estimate is only worth something once confirmed. Measure the real throughput: the first pass loads the model, the next ones give the throughput. Performance > Optimisation then shows the gap between the estimate and the measurement.",
"Mesurer le débit réel": "Measure the real throughput",
"Ouvrir l'écran du moteur": "Open the engine screen",
"Comparer un autre modèle": "Compare another model",
"Comparer les moteurs pour un modèle": "Compare the engines for a model",
# --- résumé
"Aucun moteur ne couvre ce besoin avec ce modèle sur ce serveur : réduisez le contexte ou choisissez un modèle plus léger.":
    "No engine covers this need with this model on this server: reduce the context or choose a lighter model.",
"La carte est réservée à Strata : ce modèle ne peut être servi que sur le processeur. Désactivez le profil « Strata d'abord » pour comparer les autres moteurs.":
    "The card is reserved for Strata: this model can only be served on the processor. Disable the \"Strata first\" profile to compare the other engines.",
"Ce modèle ne lit pas les images, quel que soit le moteur : choisissez un modèle de vision pour ce besoin.": "This model does not read images, whatever the engine: choose a vision model for this need.",
"Ce modèle n'annonce pas l'appel d'outils : les outils d'Open WebUI et des agents ne fonctionneront pas en mode natif.":
    "This model does not advertise tool calling: Open WebUI tools and agent tools will not work in native mode.",
"La carte n'est pas calibrée : les débits reposent sur sa bande passante théorique et sont optimistes (Optimisation > Calibrage).":
    "The card is not calibrated: throughputs rely on its theoretical bandwidth and are optimistic (Optimisation > Calibration).",
# --- placements
"Sur le processeur, sans carte graphique": "On the processor, without a graphics card",
"Sans objet sans carte graphique": "Not applicable without a graphics card",
"Ne tient pas sur la carte, même sans les experts": "Does not fit on the card, even without the experts",
"Tout le modèle de Strata sur la carte": "The whole Strata model on the card",
"Experts les plus utilisés sur la carte, copie de tous les experts en mémoire système": "Most used experts on the card, a copy of all experts in system memory",
"Sans objet ici : le modèle ne tient pas entièrement sur la carte": "Not applicable here: the model does not fit entirely on the card",
"Sans intérêt pour ce besoin : aucun gain pour une ou deux requêtes à la fois": "Of no use for this need: no gain for one or two requests at a time",
"À envisager : son traitement par lots sert ce besoin": "Worth considering: its batching serves this need",
"Incertain sur cette carte": "Uncertain on this card",
# --- limites : Ollama
"La carte est réservée à Strata (profil « Strata d'abord ») : Ollama ne sert plus que sur le processeur. Désactivez d'abord le profil pour rendre la carte à Ollama.":
    "The card is reserved for Strata (\"Strata first\" profile): Ollama now only serves on the processor. Disable the profile first to give the card back to Ollama.",
"Le modèle ne tient qu'avec le cache de contexte en q4_0 : la perte de qualité devient perceptible sur les longues conversations.":
    "The model only fits with the context cache in q4_0: the quality loss becomes noticeable on long conversations.",
"Même en débordant sur la mémoire système, le modèle ne tient pas avec ce contexte.": "Even overflowing into system memory, the model does not fit with this context.",
"Ollama fait déborder des couches entières : chaque jeton relit cette part à la vitesse de la mémoire système, bien plus lente que la carte.":
    "Ollama overflows whole layers: each token reads that part again at the speed of system memory, far slower than the card.",
"Ollama ne sait pas laisser seulement les experts en mémoire système : c'est ce que fait le moteur llama.cpp.":
    "Ollama cannot leave only the experts in system memory: that is what the llama.cpp engine does.",
"Le cache de contexte et le nombre de requêtes simultanées sont communs à tous les modèles d'Ollama : Ollama redémarre pour les appliquer et décharge les modèles en mémoire.":
    "The context cache and the number of simultaneous requests are shared by all Ollama models: Ollama restarts to apply them and unloads the models in memory.",
# --- limites : llama.cpp
"Le modèle tient déjà sur la carte avec Ollama : le moteur llama.cpp n'ajoute pas de débit, seulement ses réglages propres (cache de contexte par moteur, réutilisation des débuts d'invite).":
    "The model already fits on the card with Ollama: the llama.cpp engine adds no throughput, only its own settings (per-engine context cache, reuse of prompt beginnings).",
"Même avec tous les experts en mémoire système, l'attention et le cache de contexte ne tiennent pas sur la carte avec ce contexte.":
    "Even with all the experts in system memory, attention and the context cache do not fit on the card with this context.",
"La lecture d'une longue invite est plus lente que la génération quand des experts sont en mémoire système : le premier jeton d'un gros document ou d'une longue consigne se fait attendre.":
    "Reading a long prompt is slower than generation when experts are in system memory: the first token of a large document or a long instruction takes a while.",
"Ce modèle n'est pas à experts : llama.cpp le ferait déborder par couches, comme Ollama, sans gain de débit.":
    "This model is not a mixture of experts: llama.cpp would overflow it by layers, like Ollama, with no throughput gain.",
"La carte est réservée à Strata (profil « Strata d'abord ») : un moteur llama.cpp manquerait de mémoire vidéo. Désactivez d'abord le profil.":
    "The card is reserved for Strata (\"Strata first\" profile): a llama.cpp engine would lack video memory. Disable the profile first.",
"Un moteur llama.cpp de l'appliance ne lit pas les images (réponse 400) : ce besoin n'est pas couvert.": "A llama.cpp engine of the appliance does not read images (response 400): this need is not covered.",
"Ce modèle lit les images avec Ollama ; servi par un moteur llama.cpp, une image jointe est refusée (réponse 400).":
    "This model reads images with Ollama; served by a llama.cpp engine, an attached image is refused (response 400).",
"Les demandes en mode brut (« raw », « suffix », « context ») sont refusées par un moteur : certaines extensions de complétion de code s'en servent.":
    "Raw-mode requests (\"raw\", \"suffix\", \"context\") are refused by an engine: some code-completion extensions use them.",
"La version installée de llama-server ne sait pas placer les experts en mémoire système : mettez-la à jour.": "The installed llama-server cannot place the experts in system memory: update it.",
"La version installée de llama-server n'a pas l'option --jinja : l'appel d'outils ne fonctionnera pas.": "The installed llama-server lacks the --jinja option: tool calling will not work.",
"Installer le programme llama.cpp (Performance > llama.cpp > Programme).": "Install the llama.cpp program (Performance > llama.cpp > Program).",
"Experts verrouillés en mémoire système : ils ne sont jamais déplacés vers le disque.": "Experts locked in system memory: they are never moved to disk.",
"Démarre avec le serveur et reste chargé : ce modèle reçoit l'essentiel des demandes, personne n'attend un chargement.":
    "Starts with the server and stays loaded: this model gets most of the requests, nobody waits for a load.",
"Le routeur lui envoie les demandes de ce modèle : les applications gardent la même adresse et le même nom.": "The router sends it the requests for this model: applications keep the same address and the same name.",
# --- limites : Strata
"Strata demande une carte graphique de calcul.": "Strata requires a compute graphics card.",
"Les embeddings de la base de documents sont calculés sur le processeur : l'indexation d'un gros lot est nettement plus lente.":
    "The document base embeddings are computed on the processor: indexing a large batch is markedly slower.",
"Images : lecteur sur processeur, quelques secondes par image et environ 1 Go de mémoire système.": "Images: reader on the processor, a few seconds per image and about 1 GB of system memory.",
"Les moteurs llama.cpp déjà créés ne peuvent pas tourner pendant que Strata tient la carte.": "The llama.cpp engines already created cannot run while Strata holds the card.",
"Débit non mesuré sur cette carte : la fourchette ci-dessus encadre le résultat, la tâche « Mesurer le débit » de l'écran Strata tranche.":
    "Throughput not measured on this card: the range above brackets the result, the \"Measure throughput\" task of the Strata screen settles it.",
"Ollama gardé en annexe sur le processeur pour les embeddings et les petits modèles.": "Ollama kept as an annex on the processor for embeddings and small models.",
"Installer Strata, puis préparer le modèle (Performance > Strata > Installation et mesure).": "Install Strata, then prepare the model (Performance > Strata > Installation and measurement).",
"Réserver la carte à Strata et passer Ollama sur le processeur (Ollama redémarre).": "Reserve the card for Strata and move Ollama to the processor (Ollama restarts).",
# --- limites : vLLM
"vLLM n'est pas intégré à l'appliance : cette fiche dit seulement s'il vaudrait la peine de l'ajouter pour ce besoin.":
    "vLLM is not integrated into the appliance: this sheet only says whether it would be worth adding for this need.",
"vLLM demande une carte graphique : il ne déborde pas sur le processeur.": "vLLM requires a graphics card: it does not overflow onto the processor.",
"Carte AMD : vLLM publie des images ROCm, validées surtout sur les cartes de centre de données (Instinct) ; une Radeon grand public n'est pas garantie.":
    "AMD card: vLLM publishes ROCm images, validated mostly on data-centre cards (Instinct); a consumer Radeon is not guaranteed.",
"Carte non reconnue comme NVIDIA ou AMD : vLLM ne la prendra sans doute pas en charge.": "Card not recognised as NVIDIA or AMD: vLLM will probably not support it.",
"vLLM lit les poids au format Hugging Face (safetensors, AWQ, GPTQ) ; le GGUF d'Ollama n'y est qu'expérimental : il faudrait télécharger une seconde copie du modèle.":
    "vLLM reads weights in the Hugging Face format (safetensors, AWQ, GPTQ); Ollama's GGUF is only experimental there: a second copy of the model would have to be downloaded.",
"vLLM réserve la mémoire vidéo pour lui seul (90 % par défaut) : Ollama et les moteurs llama.cpp ne pourraient plus partager la carte.":
    "vLLM reserves the video memory for itself (90% by default): Ollama and the llama.cpp engines could no longer share the card.",
"Son intérêt : regrouper de nombreuses requêtes simultanées en lots. Pour une ou deux personnes, il n'apporte pas de débit par requête.":
    "Its benefit: batching many simultaneous requests. For one or two people, it brings no throughput per request.",
# --- Open WebUI
"Open WebUI n'est pas déployé sur ce serveur : rien à vérifier de ce côté.": "Open WebUI is not deployed on this server: nothing to check on that side.",
"Liste des modèles": "Model list",
"Open WebUI est réglé sur « llama.cpp seulement » : ce modèle n'y apparaîtra plus tant que vous ne repassez pas à « Ollama et llama.cpp » (Open WebUI > Moteurs et tâches).":
    "Open WebUI is set to \"llama.cpp only\": this model will no longer appear there until you go back to \"Ollama and llama.cpp\" (Open WebUI > Engines and tasks).",
"Le modèle reste proposé sous le même nom ; les conversations existantes continuent.": "The model is still offered under the same name; existing conversations continue.",
"Le modèle garde son nom : Open WebUI passe par le routeur, qui l'envoie au moteur. Les conversations existantes continuent.":
    "The model keeps its name: Open WebUI goes through the router, which sends it to the engine. Existing conversations continue.",
"Le modèle garde son nom dans la liste.": "The model keeps its name in the list.",
"Bouton « réflexion »": "\"Thinking\" button",
"Le filtre qui coupe la réflexion n'a pas été vérifié avec Strata.": "The filter that turns thinking off has not been verified with Strata.",
"Sans effet ici : ce modèle ne raisonne pas avant de répondre.": "No effect here: this model does not reason before answering.",
"Le filtre agit aussi sur le moteur : la consigne est traduite pour llama-server.": "The filter also acts on the engine: the instruction is translated for llama-server.",
"Le filtre coupe la réflexion du modèle, comme aujourd'hui.": "The filter turns the model's thinking off, as today.",
"Tâches de fond": "Background tasks",
"Open WebUI demande aussi au modèle les titres, les étiquettes et les suggestions de suite : avec une seule requête à la fois, elles passent avant ou après votre message. Un petit modèle dédié à ces tâches (Open WebUI > Moteurs et tâches) évite cette attente.":
    "Open WebUI also asks the model for titles, tags and follow-up suggestions: with a single request at a time, they go before or after your message. A small model dedicated to these tasks (Open WebUI > Engines and tasks) avoids this wait.",
# --- carte « Tâches de fond » d'Open WebUI
"Open WebUI demande aussi au modèle les titres, les étiquettes et les suggestions de suite de chaque conversation. Confiées à un petit modèle, ces demandes n'occupent plus le modèle principal : utile dès qu'il ne traite qu'une requête à la fois ou garde des experts en mémoire système. Choisissez un modèle léger qui ne raisonne pas avant de répondre. Open WebUI est recréé pour appliquer le choix (données conservées).":
    "Open WebUI also asks the model for the titles, tags and follow-up suggestions of each conversation. Handed to a small model, these requests no longer occupy the main model: useful as soon as it handles a single request at a time or keeps experts in system memory. Choose a light model that does not reason before answering. Open WebUI is recreated to apply the choice (data kept).",
"Modèle des tâches de fond": "Background task model",
"Le modèle de la conversation (réglage d'origine)": "The conversation's model (original setting)",
"choisissez un petit modèle installé (moins de 6 Go) : un gros modèle concurrencerait celui des conversations": "choose a small installed model (under 6 GB): a large model would compete with the conversation model",
# --- Optimisation : action « tâches de fond »
"Titres, étiquettes et suggestions de suite n'occupent plus le modèle des conversations.": "Titles, tags and follow-up suggestions no longer occupy the conversation model.",
"Confier les tâches de fond d'Open WebUI à un petit modèle": "Hand Open WebUI's background tasks to a small model",
"Installer un petit modèle pour les tâches de fond d'Open WebUI": "Install a small model for Open WebUI's background tasks",
"Open WebUI demande au modèle des conversations les titres, étiquettes et suggestions de suite. Un modèle de moins de 6 Go, installé puis choisi dans Open WebUI > Moteurs et tâches, lui épargne ces demandes.":
    "Open WebUI asks the conversation model for titles, tags and follow-up suggestions. A model under 6 GB, installed then chosen in Open WebUI > Engines and tasks, spares it these requests.",
# --- messages du serveur
"Le conteneur Open WebUI est arrêté": "The Open WebUI container is stopped",
"usage inconnu": "unknown usage",
"contexte : 4096, 8192, 16384, 32768 ou 65536 jetons": "context: 4096, 8192, 16384, 32768 or 65536 tokens",
"ce modèle n'est pas installé dans Ollama": "this model is not installed in Ollama",
"Ollama ne répond pas : impossible de lire la liste des modèles": "Ollama does not answer: cannot read the model list",
"la taille de ce modèle est inconnue : l'assistant ne peut pas l'évaluer": "the size of this model is unknown: the assistant cannot evaluate it",
"ce moteur ne peut pas être mis en place depuis l'assistant": "this engine cannot be set up from the assistant",
"rien à changer : ces réglages sont déjà en place": "nothing to change: these settings are already in place",
}
P = [
# --- écran
pat("%d requête(s) simultanée(s)", "{1} simultaneous request(s)"),
pat("%n à %n", "{1} to {2}"),
pat("par requête ; %n jetons/s au total sur %d requêtes", "per request; {1} tokens/s in total over {2} requests"),
(r"estimation : (rapide|confortable|lente|très lente|non estimée)", "estimate: {1}"),
pat("%n jetons/s sur %d réponse(s)", "{1} tokens/s over {2} answer(s)"),
pat("%n à %n jetons/s", "{1} to {2} tokens/s"),
pat("%n jetons/s par requête ; %n jetons/s au total sur %d requêtes", "{1} tokens/s per request; {2} tokens/s in total over {3} requests"),
(r"Et (vLLM) \?", "What about {1}?"),
pat("environ %d s", "about {1} s"),
pat("mesuré : %n", "measured: {1}"),
pat("À savoir avant de lire ces chiffres (%d)", "Good to know before reading these figures ({1})"),
(r"([\d.,]+) jetons/s \((rapide|confortable|lente|très lente)\)", "{1} tokens/s ({2})"),
pat("%n jetons/s par requête, %n jetons/s au total sur %d requêtes", "{1} tokens/s per request, {2} tokens/s in total over {3} requests"),
pat("Réglages retenus pour ce serveur (%d)", "Settings chosen for this server ({1})"),
pat("Autres points (%d)", "Other points ({1})"),
(r"Choisir (Ollama|llama\.cpp|Strata)", "Choose {1}"),
(r"Basculer vers (Ollama|llama\.cpp|Strata)", "Switch to {1}"),
(r"Bascule faite vers (Ollama|llama\.cpp|Strata)", "Switched to {1}"),
(r"Aujourd'hui avec (Ollama|llama\.cpp|Strata|-)", "Today with {1}"),
(r"Après la bascule vers (Ollama|llama\.cpp|Strata)", "After switching to {1}"),
pat("Comparer les moteurs pour %s", "Compare the engines for {1}"),
(r"(Mémoire vidéo|Mémoire système) : (\d+) %", "{1}: {2}%"),
pat("Tâches de fond d'Open WebUI confiées à %s", "Open WebUI background tasks handed to {1}"),
pat("Après chaque réponse, Open WebUI redemande au même modèle un titre, des étiquettes et des suggestions de suite : ces demandes retardent le message suivant, surtout avec une seule requête à la fois ou des experts en mémoire système. %s convient.",
    "After each answer, Open WebUI asks the same model again for a title, tags and follow-up suggestions: these requests delay the next message, especially with a single request at a time or experts in system memory. {1} is suitable."),
# --- résumé et notes
(r"(Ollama|llama\.cpp|Strata) sert déjà ce modèle avec les réglages qui conviennent à ce besoin : rien à changer\.", "{1} already serves this model with the settings that suit this need: nothing to change."),
(r"(Ollama|llama\.cpp|Strata) reste le bon moteur pour ce besoin ; ses réglages sont à ajuster\.", "{1} remains the right engine for this need; its settings need adjusting."),
(r"(Ollama|llama\.cpp|Strata) donnerait environ (\d+) % de débit en plus que (Ollama|llama\.cpp|Strata) pour ce besoin\.", "{1} would give about {2}% more throughput than {3} for this need."),
(r"(Ollama|llama\.cpp|Strata) est le moteur qui couvre le mieux ce besoin\.", "{1} is the engine that best covers this need."),
pat("Avec %s, le débit mesuré (%n jetons/s) est loin de l'estimation (%n) : mesurez la mémoire du serveur et calibrez la carte avant de vous fier aux chiffres (Optimisation > Calibrage).",
    "With {1}, the measured throughput ({2} tokens/s) is far from the estimate ({3}): measure the server memory and calibrate the card before relying on the figures (Optimisation > Calibration)."),
pat("Ce modèle accepte au plus %d jetons de contexte : la comparaison est faite avec %d.", "This model accepts at most {1} context tokens: the comparison is made with {2}."),
pat("requêtes simultanées : 1 à %d", "simultaneous requests: 1 to {1}"),
# --- placements
pat("%d %% des couches sur la carte, le reste sur le processeur", "{1}% of the layers on the card, the rest on the processor"),
pat("Experts de %d couche(s) sur %d en mémoire système, le reste sur la carte", "Experts of {1} layer(s) out of {2} in system memory, the rest on the card"),
# --- Ollama
pat("Avec un contexte de %d jetons, le modèle tiendrait entièrement sur la carte.", "With a context of {1} tokens, the model would fit entirely on the card."),
pat("Supprimer le moteur llama.cpp « %s » : le routeur renvoie alors ce modèle à Ollama.", "Delete the llama.cpp engine \"{1}\": the router then sends this model back to Ollama."),
pat("Fixer le contexte de %s à %d jetons.", "Set the context of {1} to {2} tokens."),
(r"Passer le cache de contexte d'Ollama de (f16|q8_0|q4_0) à (f16|q8_0|q4_0)\.", "Change Ollama's context cache from {1} to {2}."),
pat("Passer Ollama de %d à %d requête(s) simultanée(s).", "Change Ollama from {1} to {2} simultaneous request(s)."),
pat("Contexte de %d jetons pour ce modèle seulement.", "Context of {1} tokens for this model only."),
(r"Cache de contexte (f16|q8_0|q4_0) et (\d+) requête\(s\) simultanée\(s\) : réglages communs à tous les modèles d'Ollama\.", "Context cache {1} and {2} simultaneous request(s): settings shared by all Ollama models."),
# --- llama.cpp
pat("Il faut %n Go de mémoire système pour les experts ; ce serveur en a %n de disponibles.", "The experts need {1} GB of system memory; this server has {2} available."),
pat("Un seul moteur occupe la carte à la fois : %d %% des demandes de la semaine visent d'autres modèles (%s), soit environ %n changement(s) par jour, chacun au prix d'un chargement d'environ %d s.",
    "A single engine holds the card at a time: {1}% of this week's requests target other models ({2}), about {3} change(s) a day, each costing a load of about {4} s."),
pat("Un seul moteur occupe la carte à la fois : alterner avec un modèle d'Ollama coûte un chargement d'environ %d s à chaque changement.",
    "A single engine holds the card at a time: alternating with an Ollama model costs a load of about {1} s at each change."),
pat("Les embeddings restent servis par Ollama : il ne reste que %n Go de mémoire vidéo à côté du moteur, l'indexation d'un gros lot de documents passera par le processeur.",
    "Embeddings are still served by Ollama: only {1} GB of video memory is left next to the engine, indexing a large batch of documents will go through the processor."),
pat("Les embeddings restent servis par Ollama, à côté du moteur (%n Go de mémoire vidéo libres).", "Embeddings are still served by Ollama, next to the engine ({1} GB of video memory free)."),
(r"Cache de contexte (f16|q8_0|q4_0) propre à ce moteur : les autres modèles ne changent pas\.", "Context cache {1} specific to this engine: the other models do not change."),
pat("Réutilisation des débuts d'invite (%d jetons) : les consignes et les outils d'Open WebUI ne sont pas relus à chaque message.",
    "Reuse of prompt beginnings ({1} tokens): the instructions and tools of Open WebUI are not read again at each message."),
pat("S'arrête après %d minutes sans demande pour rendre la carte aux autres modèles ; la demande suivante attend le chargement (environ %d s).",
    "Stops after {1} minutes without a request to give the card back to the other models; the next request waits for the load (about {2} s)."),
(r"Modifier le moteur « (.+) » : contexte (\d+), cache (f16|q8_0|q4_0), (\d+) requête\(s\) simultanée\(s\)\.", "Change the engine \"{1}\": context {2}, cache {3}, {4} simultaneous request(s)."),
(r"Modifier le moteur « (.+) » : contexte (\d+), cache (f16|q8_0|q4_0), (\d+) requête\(s\) simultanée\(s\), experts de (\d+) couche\(s\) en mémoire système\.",
 "Change the engine \"{1}\": context {2}, cache {3}, {4} simultaneous request(s), experts of {5} layer(s) in system memory."),
(r"Créer un moteur llama\.cpp pour (.+) : contexte (\d+), cache (f16|q8_0|q4_0), (\d+) requête\(s\) simultanée\(s\)\.", "Create a llama.cpp engine for {1}: context {2}, cache {3}, {4} simultaneous request(s)."),
(r"Créer un moteur llama\.cpp pour (.+) : contexte (\d+), cache (f16|q8_0|q4_0), (\d+) requête\(s\) simultanée\(s\), experts de (\d+) couche\(s\) en mémoire système\.",
 "Create a llama.cpp engine for {1}: context {2}, cache {3}, {4} simultaneous request(s), experts of {5} layer(s) in system memory."),
# --- Strata
pat("Strata ne sert que les modèles de son catalogue : c'est %s (%n Go à télécharger) qui répondra sous le nom « %s », pas %s.",
    "Strata only serves the models of its catalogue: {1} ({2} GB to download) will answer under the name \"{3}\", not {4}."),
pat("Ollama passe en annexe sur le processeur (mémoire plafonnée à %n Go) : les autres modèles demandés cette semaine (%s) y deviennent très lents ou ne tiennent plus.",
    "Ollama becomes an annex on the processor (memory capped at {1} GB): the other models requested this week ({2}) become very slow there or no longer fit."),
pat("Ollama passe en annexe sur le processeur (mémoire plafonnée à %n Go) : il ne sert plus que de petits modèles, lentement.",
    "Ollama becomes an annex on the processor (memory capped at {1} GB): it only serves small models, slowly."),
pat("Strata accepte au plus 4 requêtes simultanées ; le besoin en demande %d.", "Strata accepts at most 4 simultaneous requests; the need asks for {1}."),
pat("Strata propose des contextes de 8192 à 65536 jetons : %d sera utilisé.", "Strata offers contexts from 8192 to 65536 tokens: {1} will be used."),
pat("Contexte de %d jetons et %d requête(s) simultanée(s) : le cache d'experts de la carte reçoit le reste de la mémoire vidéo.",
    "Context of {1} tokens and {2} simultaneous request(s): the card's expert cache gets the rest of the video memory."),
pat("Activer le profil « Strata d'abord » : contexte %d, %d requête(s) simultanée(s).", "Enable the \"Strata first\" profile: context {1}, {2} simultaneous request(s)."),
pat("Déclarer Strata au routeur sous le nom « %s ».", "Declare Strata to the router under the name \"{1}\"."),
# --- vLLM
pat("vLLM garde tout le modèle sur la carte, sans débordement vers la mémoire système ni placement des experts : il lui faudrait %n Go, la carte lui en offre %n.",
    "vLLM keeps the whole model on the card, with no overflow to system memory and no expert placement: it would need {1} GB, the card offers it {2}."),
# --- Open WebUI
pat("Strata apparaît sous le nom « %s » : c'est un autre modèle dans la liste, à choisir dans chaque conversation (ou à définir comme modèle par défaut).",
    "Strata appears under the name \"{1}\": it is another model in the list, to pick in each conversation (or to set as the default model)."),
pat("La liste des plugins n'a pas pu être lue (%s) : leurs effets ne sont pas vérifiés.", "The plugin list could not be read ({1}): their effects are not verified."),
(r"(Outils|\d+ outil\(s\) installé\(s\) \(.+\)) : l'appel d'outils passe par la même traduction que llama\.cpp mais n'a pas été vérifié avec Strata ; essayez un outil simple avant de compter dessus\.",
 "{1}: tool calling goes through the same translation as llama.cpp but has not been verified with Strata; try a simple tool before relying on it."),
(r"(Outils|\d+ outil\(s\) installé\(s\) \(.+\)) : ce modèle n'annonce pas l'appel d'outils, Open WebUI ne pourra pas les appeler en mode natif\.",
 "{1}: this model does not advertise tool calling, Open WebUI will not be able to call them in native mode."),
(r"(Outils|\d+ outil\(s\) installé\(s\) \(.+\)) : la version installée de llama-server n'a pas l'option --jinja, les appels d'outils ne seront pas compris\.",
 "{1}: the installed llama-server lacks the --jinja option, tool calls will not be understood."),
(r"(Outils|\d+ outil\(s\) installé\(s\) \(.+\)) : le moteur traduit les appels d'outils natifs avec le gabarit du modèle\.", "{1}: the engine translates native tool calls with the model's template."),
(r"(Outils|\d+ outil\(s\) installé\(s\) \(.+\)) : appel d'outils natif pris en charge par Ollama pour ce modèle\.", "{1}: native tool calling supported by Ollama for this model."),
(r"(\d+) outil\(s\) installé\(s\) \((.+)\)", "{1} tool(s) installed ({2})"),
pat("Avec %d jetons de contexte, un fichier .pptx joint volumineux ne passera pas : l'assistant en demande au moins %d.",
    "With {1} context tokens, a large attached .pptx file will not fit: the assistant needs at least {2}."),
pat("Contexte suffisant (%d jetons), mais l'assistant est à rebâtir sur le modèle de Strata (Open WebUI > Plugins > Assistant PowerPoint).",
    "Enough context ({1} tokens), but the assistant has to be rebuilt on the Strata model (Open WebUI > Plugins > PowerPoint assistant)."),
pat("Contexte suffisant (%d jetons) pour reprendre un fichier .pptx joint.", "Enough context ({1} tokens) to reuse an attached .pptx file."),
pat("Titres, étiquettes et suggestions de suite sont confiés à %s : ils n'occupent plus le modèle des conversations.",
    "Titles, tags and follow-up suggestions are handed to {1}: they no longer occupy the conversation model."),
pat("Titres, étiquettes et suggestions de suite passent en parallèle de vos messages (%d requêtes simultanées).",
    "Titles, tags and follow-up suggestions run in parallel with your messages ({1} simultaneous requests)."),
]
