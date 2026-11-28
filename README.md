# PR Review Control

This repository hosts the control workflow for the PR review agent. The bootstrap
workflow builds from a digest-pinned Python image and exercises a fixed fixture
under the container profile. The uploaded logs are smoke evidence. They carry
no write authority. The workflow currently accepts no reviewed-repository
inputs. A manual run signs fixed smoke evidence in the controller, using
RUNNER_RECEIPT_KEY from the protected pr-review-controller environment.
Configure that environment to allow deployments only from the protected main
branch. The push-triggered smoke job uses the separate runner-smoke environment.

The PR-bound format-candidate workflow checks an open same-repository input
against its supplied head SHA. It independently constructs the candidate Git
tree using a digest-pinned base image and hash-pinned isolated Ruff. The
candidate receipt covers the static mechanical checks and carries no
publication authorization. Required application test evidence is a separate
publication prerequisite.
