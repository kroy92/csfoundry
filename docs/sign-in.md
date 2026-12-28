# Signing in

An agent's `auth` setting in `csfoundry.toml` says how csfoundry signs in to it. Every ID and secret is written as
`env:NAME`, and its value comes from the environment variable `NAME`. `csfoundry new <folder> --auth METHOD`
makes a project with the right settings for a method.

## The ten methods

| `auth` | Channel | Needs | Signs in with |
|---|---|---|---|
| `directline_token_endpoint` | Direct Line | `token_endpoint` | A Direct Line token from the agent's token endpoint (Channels > Native app). For agents with no sign-in. |
| `directline_secret` | Direct Line | `secret` | A Direct Line token made from the agent's Direct Line secret ("Require secured access" on). |
| `user_device_code` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: a device code once, then the saved sign-in. |
| `user_browser` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: a browser window once, then the saved sign-in. |
| `user_cached` | Agents SDK | `tenant_id`, `client_id`, `user` | MSAL: only the sign-in that `csfoundry signin` saved. For pipelines. |
| `app_secret` | Agents SDK | `tenant_id`, `client_id`, `secret` | azure-identity `ClientSecretCredential`. |
| `app_certificate` | Agents SDK | `tenant_id`, `client_id`, `certificate` | azure-identity `CertificateCredential` (a PEM file with the key). |
| `app_managed_identity` | Agents SDK | nothing (`client_id` for a user-assigned identity) | azure-identity `ManagedIdentityCredential`. |
| `app_workload_identity` | Agents SDK | `tenant_id`, `client_id` | azure-identity `WorkloadIdentityCredential` (reads `AZURE_FEDERATED_TOKEN_FILE`). |
| `app_azure_pipelines` | Agents SDK | `tenant_id`, `client_id`, `service_connection_id` | azure-identity `AzurePipelinesCredential` (reads `SYSTEM_ACCESSTOKEN`). |

- `user` is the test user's sign-in name. A sign-in with any other account is refused and forgotten.
- The test user's sign-in is saved encrypted (with DPAPI on Windows), in `%LOCALAPPDATA%\csfoundry\sign-ins`,
  one file for each project, agent and user. It is never in the project folder.
- A live run never asks anyone to sign in in the middle of it. Sign in once with `csfoundry signin <folder>`.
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

## The judge and Dataverse

`[judge]` and `[dataverse]` sign in with their own `auth` setting:

| `auth` | Signs in with |
|---|---|
| `azure_cli` (the default) | The account of `az login`. With `tenant_id`, that tenant's account. |
| `managed_identity` | azure-identity `ManagedIdentityCredential` (`client_id` for a user-assigned identity). |
| `azure_pipelines` | azure-identity `AzurePipelinesCredential`: needs `tenant_id`, `client_id`, `service_connection_id`. |
| `api_key` (judge only) | The key in `api_key`. |

Check every sign-in before a live run with `csfoundry check <folder> --preflight`.
