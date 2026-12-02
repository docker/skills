# Docker Skills for Claude Code

Docker-authored knowledge skills for AI coding agents across Dockerfiles, Compose, Docker Agent, Docker Sandboxes, and safe Docker workflows.

## Install

In Claude Code:

```
/plugin marketplace add docker/skills
/plugin install docker-skills@docker
```

## Skills

This plugin installs the following skills. Claude loads each one when a
task matches its description, or when you invoke it by name.

- `docker-project-foundations`: Guidance for initializing and structuring a Dockerized project.
- `docker-build-strategies`: Strategies for efficient, secure, and optimized Docker image builds.
- `docker-compose-patterns`: Patterns for robust, maintainable Docker Compose configurations.
- `docker-sandboxes-lifecycle`: Create, reattach to, and tear down local `sbx` sandboxes; choose workspace bind-mount vs --clone isolation.
- `docker-sandboxes-network-credentials`: Configure sandbox network egress policy and provision service/registry credentials safely through the proxy-injection model.
- `docker-sandboxes-kits` (experimental): Author, verify, publish, and compose sandbox kits with the v3 descriptor (workload/mixin, capabilities, buildx, kit-tck), and reference them from sbxenv.yaml.
- `docker-agent-config`: Reference and rules for authoring agent.yaml configs for Docker Agent (cagent) — agents, models, providers, toolsets, and multi-agent teams.
- `docker-agent-run`: Rules for running Docker Agent locally — safety/approval modes, sandbox isolation, aliases, worktrees, and troubleshooting a run.
- `docker-agent-deploy`: Rules for exposing Docker Agents as servers, distributing them via OCI registries, and evaluating them for regressions in CI.
- `docker-docs` (experimental): Answer questions about any Docker product from current, cited official Docker documentation, using the Docker docs MCP search tool or the docs.docker.com llms.txt and Markdown fallback.
- `docker-destructive-guardrails`: Cross-product policy for confirming irreversible or destructive Docker operations before running them.

## Docker docs MCP server

The plugin registers a remote, read-only Docker documentation search
server. It needs no account, key, or configuration:

- `docker-docs`: https://ai-backend-service.docker.com/mcp

## More information

- Documentation: https://docs.docker.com/ai/skills/
- Source and issues: https://github.com/docker/skills
- Privacy: https://www.docker.com/legal/privacy/
- License: Apache-2.0

This folder is generated from the source repository; do not edit it here.
