# LibreChat : connexion unique (OpenID Connect) réglable dans la console.
E = {
"Connexion unique (SSO)": "Single sign-on (SSO)",
"LibreChat ne lit pas les en-têtes d'identité du bastion : il ouvre sa propre session OpenID Connect sur le même fournisseur. Dans Keycloak, créez un client confidentiel avec l'adresse de retour ci-dessous ; côté bastion, mode « OIDC délégué à l'application » avec l'adresse d'entrée ci-dessous.":
    "LibreChat does not read the bastion's identity headers: it opens its own OpenID Connect session on the same provider. In Keycloak, create a confidential client with the return address below; on the bastion side, use the \"OIDC delegated to the application\" mode with the entry address below.",
"Adresse de retour (Keycloak)": "Return address (Keycloak)",
"Adresse d'entrée (bastion)": "Entry address (bastion)",
"Connexion unique (OpenID Connect)": "Single sign-on (OpenID Connect)",
"Émetteur (realm Keycloak)": "Issuer (Keycloak realm)",
"Identifiant du client": "Client ID",
"Secret du client": "Client secret",
"enregistré : laisser vide pour le garder": "saved: leave empty to keep it",
"Redirection automatique (aucun écran de connexion LibreChat)": "Automatic redirect (no LibreChat sign-in screen)",
"Garder la connexion par e-mail et mot de passe": "Keep email and password sign-in",
"Proxys devant LibreChat (bastion : 1)": "Proxies in front of LibreChat (bastion: 1)",
"Enregistrer et appliquer": "Save and apply",
"Enregistré : LibreChat redémarre avec ces réglages.": "Saved: LibreChat is restarting with these settings.",
"Enregistré.": "Saved.",
"LibreChat : agents, artefacts, MongoDB. Même adresse publique et même HTTPS ; connexion unique (SSO) réglable après le déploiement ; mot de passe, recherche web et limites : à venir.":
    "LibreChat: agents, artifacts, MongoDB. Same public address and same HTTPS; single sign-on (SSO) can be set after deployment; password, web search and limits: coming.",
"adresse de l'émetteur : https://<keycloak>/realms/<realm>": "issuer address: https://<keycloak>/realms/<realm>",
"identifiant du client invalide": "invalid client ID",
"secret du client absent ou invalide (8 à 256 caractères visibles, sans espace)": "client secret missing or invalid (8 to 256 visible characters, no space)",
"nombre de proxys invalide": "invalid number of proxies",
"nombre de proxys : 0, 1 ou 2": "number of proxies: 0, 1 or 2",
}
