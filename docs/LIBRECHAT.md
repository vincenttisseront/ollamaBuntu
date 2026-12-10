# LibreChat : connexion unique (SSO) derrière un bastion avec Keycloak

LibreChat est déployé et géré par la console (Interface de chat > LibreChat). Son fichier d'environnement, `/etc/ollamabuntu/librechat.env`,
est **réécrit à chaque « Appliquer »** : n'y ajoutez rien à la main, utilisez la carte « Connexion unique (SSO) ».
**Rien ici n'a été testé sur un bastion réel** ; les tests automatiques vérifient les variables écrites, pas la connexion elle-même.

## Pourquoi OpenID Connect et pas des en-têtes

Open WebUI sait lire des en-têtes d'identité de confiance (`X-Remote-User`, `X-Forwarded-Email`). LibreChat n'a pas de mode équivalent : il ouvre sa
propre session OpenID Connect sur le même fournisseur que le bastion (mode « OIDC délégué à l'application »). L'utilisateur déjà connecté au bastion
ne retape rien : avec la redirection automatique, il ne voit aucun écran de connexion LibreChat. Le contrôle d'accès du bastion (`auth_request`) reste actif.

## Mise en place

1. **Keycloak**, realm du portail : client confidentiel `librechat`, URI de redirection = « Adresse de retour » affichée par la console
   (`https://<adresse publique>/oauth/openid/callback`).
2. **Bastion** : accès `subdomain_proxy`, authentification `sso`, pont SSO `app_oidc`, URL d'entrée = « Adresse d'entrée » affichée par la console
   (`https://<adresse publique>/oauth/openid`).
3. **Console** > Interface de chat > LibreChat > Connexion unique : émetteur `https://<keycloak>/realms/<realm>`, identifiant et secret du client,
   « Proxys devant LibreChat » = 1 (le nginx du bastion), puis « Enregistrer et appliquer » (le conteneur est recréé, les données sont conservées).

L'**adresse publique** doit être celle que les utilisateurs tapent (« Adresse commune » de la console) : une faute (par exemple `openwebui` pour
`open-webui`) casse les cookies et le retour de Keycloak.

## Réglages

| Réglage | Effet |
|---|---|
| Redirection automatique | Pas d'écran de connexion LibreChat ; ferme la connexion par mot de passe (elle n'a de sens que si OpenID est seul). |
| Garder la connexion par e-mail et mot de passe | Garde un accès de secours si Keycloak est indisponible (décoché d'office avec la redirection). |
| Proxys devant LibreChat | `TRUST_PROXY` : 1 derrière le seul nginx du bastion, 2 s'il y a un second proxy. |

Les comptes sont créés à la première connexion SSO. Pour revenir en arrière, décochez « Connexion unique » : les variables `OPENID_*` sont retirées et
la connexion par e-mail est rétablie.

## Limites

- Une déconnexion dans LibreChat seul ne ferme pas la session du bastion ni celle de Keycloak : revenir sur l'adresse reconnecte sans question. La
  déconnexion du portail coupe l'accès.
- LibreChat parle au routeur sans en-tête d'identité : le routeur identifie un client par sa clé d'API, pas par l'utilisateur de LibreChat.
