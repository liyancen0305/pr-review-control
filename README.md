# PR Review Control

This repository hosts the control workflow for the PR review agent. The bootstrap
workflow builds from a digest-pinned Python image and exercises a fixed fixture
under the container profile. The uploaded logs are smoke evidence. They carry
no write authority. The workflow currently accepts no reviewed-repository
inputs and has no receipt-signing job. Keep the future signing key in the
protected pr-review-controller environment.
