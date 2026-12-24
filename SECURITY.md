# Security policy

## Reporting a vulnerability

Report vulnerabilities privately through GitHub: **Security → Report a vulnerability** in [this repository](https://github.com/quasipapa/hass-loewe-tv/security/advisories/new). Please do not open a public issue for them.

Include the integration version, the Home Assistant version and the steps to reproduce. Leave out details of your own network and Home Assistant set-up that are not needed to reproduce the problem.

## Scope

The integration talks to the TV on the local network (Loewe Remote API, SOAP over HTTP without encryption, as the TV offers it) and fetches pictures from the services in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Vulnerabilities of the TV's own API are out of scope; report them to Loewe.

Problems that also occur in the original integration: report them to [gadgetbazza/hass-loewetv-remoteapi](https://github.com/gadgetbazza/hass-loewetv-remoteapi) as well.
