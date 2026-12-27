# Choose your setup

Use **the simplest path that is useful**. Both begin with a private Claude Project and [the same instructions](../PROJECT-INSTRUCTIONS.md).

| | Project-only (phone or browser) | Project + local engine |
|---|---|---|
| What you get | Read-only history/your own input and proposed session in chat | Same, plus local dashboard, private files and optional scripts |
| What Claude accesses | Only supplied project knowledge, selected cloud repositories and enabled verified connectors | Only specifically granted `athlete-os/` folder, provider credentials used locally, and authorized connections |
| Strava | Official MCP if available in your Claude account and you have a paid Strava plan | Official MCP, then a verified normalized local import; no assumed direct dashboard feed |
| Garmin | No local connector here | Official personal API, read-only; actual fields vary |
| Whoop, Oura | No promise of native integration; confirm live availability before using | Own registered OAuth apps, explicit authorization |
| Apple Health | No local export endpoint; native connection, if available, is only an ad-hoc source until tested | Optional local export, never a primary readiness source |
| Dashboard | Conversation or sample; no real local HTML | Loopback-only local dashboard |
| Scheduled runs | Optional Cowork remote review task with verified cloud access; no local vault/device effects | Optional local daily scheduler with approved, tested scopes (weekly review is manual) |
| Watch push | Off / not supported | Off / not supported |
| Telegram | Off / not supported by this path | Optional local feature only after verification and separate consent |

Classic Claude Projects have instructions and knowledge; a folder-linked Cowork Project can access the specifically selected folder on desktop with the app available. A separate Code session opened on your clone reads `CLAUDE.md`, not automatically your Project's knowledge. See [official Cowork/Project access](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile).

Cloud scheduled tasks run remotely and cannot claim access to your local vault. A local OS scheduler needs the machine awake/logged in and authenticated; no silent permission bypass. Review-only is the default. No paid hardware or extra subscription is needed to try the sample.
