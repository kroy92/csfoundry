# Signing in

An agent's `auth` setting in `csfoundryevals.toml` says how csfoundryevals signs in to it. Every ID and secret is
written as `env:NAME`, and its value comes from the environment variable `NAME`.
`csfoundryevals new <folder> --auth METHOD` makes a project with the right settings for a method.

## The ten methods

| `auth` | Channel | Needs | Signs in with |
|---|---|---|---|
| `directline_token_endpoint` | Direct Line | `token_endpoint` | A Direct Line token from the agent's token endpoint (Channels > Native app). For agents with no sign-in. |
| `directline_secret` | Direct Line | `secret` | A Direct Line token made from the agent's Direct Line secret ("Require secured access" on). |
| `user_device_code` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: a device code once, then the saved sign-in. |
| `user_browser` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: a browser window once, then the saved sign-in. |
| `user_cached` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: only the sign-in that `csfoundryevals signin` saved. For pipelines. |
| `app_secret` | Agents SDK | `tenant_id`, `client_id`, `secret` | azure-identity `ClientSecretCredential`. |
| `app_certificate` | Agents SDK | `tenant_id`, `client_id`, `certificate` | azure-identity `CertificateCredential` (a PEM file with the key). |
| `app_managed_identity` | Agents SDK | nothing (`client_id` for a user-assigned identity) | azure-identity `ManagedIdentityCredential`. |
| `app_workload_identity` | Agents SDK | `tenant_id`, `client_id` | azure-identity `WorkloadIdentityCredential` (reads `AZURE_FEDERATED_TOKEN_FILE`). |
| `app_azure_pipelines` | Agents SDK | `tenant_id`, `client_id`, `service_connection_id` | azure-identity `AzurePipelinesCredential` (reads `SYSTEM_ACCESSTOKEN`). |

- `user` is the test user's sign-in name. A sign-in with any other account is refused and forgotten.
- The test user's sign-in is saved encrypted (with DPAPI on Windows), in `%LOCALAPPDATA%\csfoundry\sign-ins`,
  one file for each project, agent and user. It is never in the project folder. The folder keeps csfoundryevals'
  old name, so a sign-in saved before the rename still works.
- A live run never asks anyone to sign in in the middle of it. Sign in once with `csfoundryevals signin <folder>`.
- An Agents SDK agent is named by `environment_id` and `schema_name`, or by its `connection_url` (Channels >
  App). `cloud` (like `Prod`, `High` or `Mooncake`) and `agent_type` (`published` or `prebuilt`) are optional.
- With `region = "auto"`, a Direct Line agent's region is found through its token endpoint.

## Sign-in cards

An agent set to "Authenticate manually" sends a sign-in card. `cf.sign_in(chat)` answers it the way the agent's
`sign_in` setting says:

| `sign_in` | Needs | How |
|---|---|---|
| `sso` | `sso_tenant_id`, `sso_client_id`, `sso_scope`, `user` | The test user's saved sign-in gives a token to the agent's Token exchange URL (`sso_scope`), sent in the invoke `signin/tokenExchange`. The token goes to no other address. |
| `token_post` | `sso_token` | The token in `sso_token` is posted to the card's secure address. Direct Line only. |
| `manual` | nothing | A person opens the card's link, signs in and types the validation code. Only with `pytest -s` in a terminal. |

Over the Agents SDK an agent remembers a sign-in, so its card may come only once: use
`cf.sign_in(chat, only_if_asked=True)`.

After `cf.sign_in`, the checks look at the agent's reply to the sign-in. A judge looks at the step that asked for
it: the question sent before the sign-in card, with the agent's whole reply, the answer after the sign-in included.
A sign-in that the greeting asked for is judged on its own, since nothing was sent before it.

## The judge and Dataverse

`[judge]` and `[dataverse]` sign in with their own `auth` setting:

| `auth` | Signs in with |
|---|---|
| `azure_cli` (the default) | The account of `az login`. With `tenant_id`, that tenant's account. |
| `managed_identity` | azure-identity `ManagedIdentityCredential` (`client_id` for a user-assigned identity). |
| `azure_pipelines` | azure-identity `AzurePipelinesCredential`: needs `tenant_id`, `client_id`, `service_connection_id`. |
| `api_key` (judge only) | The key in `api_key`. |

Check every sign-in before a live run with `csfoundryevals check <folder> --preflight`.

## Setting each one up

Find the agent's row, then do its steps. Every value goes into the project's `.env` (or the pipeline's variables)
under the name its `env:NAME` gives; `csfoundryevals new <folder> --auth METHOD` writes the settings and `.env.example`.

| The agent in Copilot Studio | `auth` |
|---|---|
| No authentication, "Require secured access" off | `directline_token_endpoint` |
| No authentication, "Require secured access" on | `directline_secret` |
| Authenticate with Microsoft, or Authenticate manually with Microsoft Entra ID | `user_device_code`, `user_browser` or `user_cached` (a test user) |
| Authenticate manually, where the chat shows a sign-in card | a Direct Line or user method, with `sign_in` (`sso`, `token_post` or `manual`) |
| Microsoft Copilot harness, No authentication, shared with an app | `app_secret`, `app_certificate`, `app_managed_identity`, `app_workload_identity` or `app_azure_pipelines` |

### Direct Line, with no sign-in

1. Settings > Security > Authentication: **No authentication**. Publish the agent: Direct Line talks to the
   published version only.
2. Secured access off: Channels > Native app (it was called Mobile app) > **Token Endpoint** is `token_endpoint`.
   Secured access on (Settings > Security > Web channel security): **Secret 1** is `secret`. Keep `token_endpoint`
   with `region = "auto"` too, so csfoundryevals finds the agent's region; turning secured access on or off can take up
   to two hours to work.

Least access: a token endpoint needs no identity, but anyone who finds it can chat with the agent, so use it only
for test agents without private data. A secret goes only into `.env` or a secret variable; the channel has two, so
swap to the other one and then regenerate the first.

### A signed-in test user, over the Agents SDK

1. Microsoft Entra ID > App registrations > New registration (single tenant, in the agent's tenant): the test
   client. Its Application (client) ID is `client_id`, its Directory (tenant) ID `tenant_id`.
2. API permissions > Add a permission > APIs my organization uses > **Power Platform API** > Delegated
   permissions > **CopilotStudio.Copilots.Invoke**. Grant admin consent if the tenant asks for it.
3. Authentication: for `user_browser`, add **Mobile and desktop applications** with the redirect URI
   `http://localhost`; for `user_device_code` and `user_cached`, set **Allow public client flows** to Yes. Make no
   client secret: this app is a public client.
4. In Copilot Studio: publish the agent and share it with the test user. Copy the environment id and the agent's
   schema name (Settings > Advanced > Metadata), or the **Connection string** (Channels > App, under Microsoft 365
   Agents SDK) as `connection_url`.
5. `csfoundryevals signin <folder>` signs the test user in once on this computer.

Least access: the test user is a test account that can use only the agents under test, with no admin roles and
its own test data. The test client has only the delegated permission, so it can do nothing the test user can't.

### Sign-in cards (Authenticate manually)

For single sign-on (`sign_in = "sso"`):

1. Settings > Security > Authentication: **Authenticate manually**, service provider **Microsoft Entra ID V2 with
   client secrets** (with federated credentials, csevals saw every token exchange refused with 412).
2. The agent's own app registration (the one with that client secret) exposes an API with a scope: its address is
   the agent's **Token exchange URL**, and `sso_scope`.
3. A second app registration, the test client (`sso_client_id`, in `sso_tenant_id`): a public client with the
   delegated permission to that scope and admin consent, added to the scope's authorised client applications.
4. `csfoundryevals signin <folder>` saves the test user's sign-in for that scope. csfoundryevals sends the token
   only when a card asks for exactly `sso_scope`.

`token_post` takes `sso_token`, a token from another provider (Direct Line only). `manual` needs a person at the
keyboard (`pytest -s`), who opens the card's link, signs in and types the code; the code is hidden from everything
printed or saved.

### An app with no user (Microsoft Copilot harness)

1. Microsoft Entra ID > App registrations > New registration (single tenant). API permissions > **Power Platform
   API** > Application permissions > **CopilotStudio.Copilots.Invoke**, with admin consent.
2. Certificates & secrets: upload the certificate's public part (keep the private key in a PEM file outside the
   repository, as `certificate`), or for `app_azure_pipelines` add a federated credential for the pipeline's service
   connection. A client secret (`app_secret`) only for a short test.
3. In Copilot Studio: share the agent with the app, set it to **No authentication**, publish it, and copy the
   **Connection string** (Channels > App) as `connection_url`. Check the agent's other channels: sharing it with the
   app doesn't protect a channel anyone can open.
4. The environment must allow app-only (S2S) access; where it doesn't, the service answers "App-only S2S access is
   not enabled for this environment" (405), and the agent can be tested only as a signed-in user. A Copilot harness
   agent set to No authentication takes a signed-in user too: `examples/shop` tests CSE-Copilot that way.

Least access: the app has only the application permission, and only the agents shared with it.

### The judge, Dataverse and Application Insights

- The judge's identity: the **Cognitive Services OpenAI User** role on the model's resource; for the safety judges
  also access to the Foundry project.
- Dataverse's identity: a security role that can only read the tables the checks read (`cf.read_rows`,
  `cf.expect_rows`). On a laptop add the agent's tenant to the Azure CLI once:
  `az login --tenant <tenant id> --allow-no-subscriptions`, and set the table's `tenant_id`.
- Application Insights' identity: **Monitoring Reader** on the resource (`cf.expect_answer_outcome`).
