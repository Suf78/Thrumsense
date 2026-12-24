# Design Spec — Thrumsense

**Product name (working):** Thrumsense — Real-Time IoT Sensor Monitoring System

## 1. Theme understanding

The project is an *operations / observability* tool: operators glance at it to answer three questions fast:

1. **Is everything okay right now?**
2. **What changed, and when?**
3. **Which sensor do I need to look at?**

So the design theme is **"calm control room"**: quiet by default, loud only when something is wrong. Colour is reserved for *status*, never decoration.

## 2. UI/UX style chosen

**Dark-first "Mission-Control Bento" dashboard** (light mode available).

| Decision | Choice | Why |
|---|---|---|
| Layout | **Bento grid** of cards (KPI strip → main chart → alert feed → sensor health grid) | Familiar from modern monitoring tools (Grafana, Datadog); each card answers one question; works on laptop and projector |
| Hierarchy | **Status-first / exception-first** | Healthy = muted; anomalies = highlighted. Reduces cognitive load |
| Surface style | Flat dark surfaces with 1px borders and a very soft glow on live elements (not heavy glassmorphism) | Better chart legibility and performance in Dash |
| Interaction | Global filters (sensor, time range) in a top bar; click a health tile to drill into that sensor; **time-travel scrubber** for replay | Matches the "time-window query" focus of the project |
| Data viz | Line charts with threshold bands + anomaly markers, sparklines in KPI cards, heat-strip for hourly health | Shows "normal vs abnormal" visually |
| Theming | Dark default + light toggle via CSS variables (`data-theme`) | Requested; also good for demo in bright rooms |
| Motion | Subtle, purposeful: pulsing "LIVE" dot, count-up on KPI change, alert slide-in, chart transitions 300 ms | Conveys "real-time" without distraction; disabled under `prefers-reduced-motion` |
| Accessibility | WCAG AA contrast, status never colour-only (icon + label + colour), keyboard-focus rings | Operators may be colour-blind; also scores well in review |

### Why not other styles?
- **Heavy glassmorphism / neumorphism:** poor contrast and slow rendering with many Plotly charts.
- **Multi-page admin template:** too much navigation for a 1–2 day build; single-screen with drill-down is faster and demos better.

## 3. Colour palette

Semantic colours stay identical across themes so status is learned once.

### Dark theme (default)
| Token | Hex | Use |
|---|---|---|
| `--bg` | `#0B1220` | App background |
| `--surface` | `#111A2E` | Cards |
| `--surface-2` | `#16223B` | Raised/hover |
| `--border` | `#22304F` | Card borders, grid lines |
| `--text` | `#E6EDF7` | Primary text |
| `--text-muted` | `#8FA1BF` | Secondary text |
| `--primary` | `#2DD4BF` | Brand, selected state, main line |
| `--accent` | `#818CF8` | Secondary series, comparisons |
| `--ok` | `#34D399` | Healthy |
| `--warn` | `#FBBF24` | Warning |
| `--critical` | `#F87171` | Critical / sensor fault |
| `--info` | `#60A5FA` | Informational |

### Light theme
| Token | Hex |
|---|---|
| `--bg` | `#F4F7FB` |
| `--surface` | `#FFFFFF` |
| `--surface-2` | `#EEF2F9` |
| `--border` | `#D9E1EF` |
| `--text` | `#0F172A` |
| `--text-muted` | `#5B6B88` |
| `--primary` | `#0D9488` |
| `--accent` | `#4F46E5` |
| `--ok` | `#059669` |
| `--warn` | `#B45309` |
| `--critical` | `#DC2626` |
| `--info` | `#2563EB` |

Multi-series chart order: `primary → accent → info → warn → #F472B6 → #A3E635`.

## 4. Font palette

| Role | Font | Fallback | Why |
|---|---|---|---|
| Headings / brand | **Space Grotesk** (600, 700) | system-ui | Technical, distinctive, still readable |
| Body / UI | **Inter** (400, 500, 600) | system-ui | Excellent legibility at small sizes |
| Numbers / timestamps / sensor IDs | **JetBrains Mono** (400, 500) | ui-monospace | Tabular figures keep changing numbers from "jittering" |

Type scale (rem): 0.75 / 0.875 / 1 / 1.25 / 1.5 / 2.25 (KPI value). Load from Google Fonts with `display=swap`.

## 5. Screen layout (single page + drawer)

```
┌──────────────────────────────────────────────────────────────────────┐
│ ◉ Thrumsense   [Sensor ▾] [Range ▾]  ▶ Replay 1h=1s  ⏱ scrubber  ☾/☀ │  Top bar
├──────────────┬──────────────┬──────────────┬─────────────────────────┤
│ Sensors OK   │ Active alerts│ Data quality │ Fleet health score      │  KPI strip (sparklines)
├──────────────┴──────────────┴──────────────┴─────────────────────────┤
│  Main time-series chart (threshold band + adaptive band + anomalies)  │
├───────────────────────────────────────┬──────────────────────────────┤
│  Sensor health grid (tiles, 0–100)    │  Live alert feed (slide-in)  │
├───────────────────────────────────────┴──────────────────────────────┤
│  Hourly/Daily min-max-avg  |  Sensor comparison  |  Benchmark Lab tab │
└──────────────────────────────────────────────────────────────────────┘
```

## 6. Key UX flows
1. **Glance:** open app → KPI strip + health grid tell if anything is wrong in <3 s.
2. **Investigate:** click a red tile → main chart filters to that sensor, alert feed filters, explanation shows "*why flagged*".
3. **Time-travel:** drag scrubber or press Replay → the system "re-lives" the 2004–05 data as if live.
4. **Prove performance:** Benchmark Lab tab → run query with/without index and cache → bar chart of latencies.

## 7. Implementation notes (Dash)
- Use `dash-bootstrap-components` for grid only; own `assets/style.css` for tokens.
- Theme toggle: clientside callback sets `document.documentElement.dataset.theme`.
- Plotly template switched with the theme (`plotly_dark` base, override with tokens).
- Animations in pure CSS (`@keyframes pulse`, `slideIn`); wrap in `@media (prefers-reduced-motion: no-preference)`.
- Refresh via `dcc.Interval` (1 s during replay, 5 s idle).
