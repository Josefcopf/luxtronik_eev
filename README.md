# Luxtronik EEV

Home Assistant integration that reads the **electronic expansion valve (EEV)
openings** of a Luxtronik 2.1 heat pump controller (Alpha Innotec, Novelan, …)
from its built-in web interface.

It is meant to run **next to** the main
[Luxtronik integration](https://github.com/BenPru/luxtronik), which talks to the
controller over port 8889 only. That protocol does not carry the EEV values, so
this integration reads them from port 8214, the way the controller's own web UI
does. See [BenPru/luxtronik#910](https://github.com/BenPru/luxtronik/issues/910)
for the background.

*Česky níže.*

## Entities

| Entity | Description |
|---|---|
| `sensor.<prefix>_eev_heating` | EEV heating opening, % |
| `sensor.<prefix>_eev_cooling` | EEV cooling opening, % (only if the controller shows it) |

Values are refreshed once a minute by default. To change it, open Settings →
Devices & services → Luxtronik EEV → **Configure** and pick 10 s, 30 s, 1 min
or 5 min — ideally the same interval as the Luxtronik integration, so the charts
line up.

## Installation

### HACS (custom repository)

1. HACS → ⋮ → **Custom repositories** → add
   `https://github.com/Josefcopf/luxtronik_eev`, category **Integration**.
2. Install **Luxtronik EEV** and restart Home Assistant.

### Manual

Copy `custom_components/luxtronik_eev` into `/config/custom_components/` and
restart Home Assistant.

## Setup

Settings → Devices & services → **Add integration** → *Luxtronik EEV*.

| Field | Default |
|---|---|
| Controller IP address | taken from the Luxtronik integration, if installed |
| Web interface password | `999999` (factory default) |
| Entity ID prefix | taken from the Luxtronik integration, if installed |

The setup checks that the web interface actually shows EEV values before it
creates anything.

## How it works

1. Connects to `ws://<host>:8214` with the `Lux_WS` subprotocol.
2. Sends `LOGIN;<password>`; the controller answers with its menu.
3. Sends `GET;<id>` for the first menu entry (*Information*) and reads the rows.

The EEV rows are found by their `EEV` prefix and order (heating first, cooling
second), so it works whatever display language the controller uses. Nothing is
written to the controller.

## Tested on

- Alpha Innotec Hybrox 5 (LP5V), firmware V3.92.3

Reports from other models are welcome – please open an issue with your model,
firmware and whether the values match the controller's web UI.

---

## Česky

Integrace pro Home Assistant, která čte **otevření elektronických expanzních
ventilů (EEV)** z webového rozhraní regulátoru Luxtronik 2.1. Běží vedle hlavní
integrace [Luxtronik](https://github.com/BenPru/luxtronik), která EEV nečte.

**Instalace:** HACS → ⋮ → *Vlastní repozitáře* → přidat
`https://github.com/Josefcopf/luxtronik_eev` jako *Integrace* → nainstalovat →
restartovat HA. Pak Nastavení → Zařízení a služby → **Přidat integraci** →
*Luxtronik EEV*. IP adresa a předpona entit se předvyplní z integrace Luxtronik,
heslo webového rozhraní je z výroby `999999`.

Integrace do regulátoru nic nezapisuje, jen čte hodnoty, které ukazuje jeho
webové rozhraní, výchozí je jednou za minutu. Interval změníte v Nastavení →
Zařízení a služby → Luxtronik EEV → **Konfigurovat** (10 s, 30 s, 1 min, 5 min);
nejlépe stejně jako v integraci Luxtronik, aby grafy seděly.

## License

MIT
