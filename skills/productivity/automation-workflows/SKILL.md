---
name: automation-workflows
description: Design reliable scheduled and event-driven workflows.
version: 0.1.0
author: User, Ethos Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  ethos:
    tags: [automation, scheduling, monitoring, reliability]
    related_skills: [persistent-computing]
---
# Automation workflows

## When to Use
Use this skill for reminders, recurring jobs, scheduled scripts, event-driven actions, monitors, and unattended workflows.

## Workflow
1. Classify the request as a one-time task, a recurring schedule, an event-triggered workflow, or a persistent service. Do not schedule a finite current task merely to wait for it.
2. Write the exact trigger, timezone, cadence, condition, action, destination, permissions, expiry, and failure behavior before implementation.
3. Prefer the simplest native scheduler or event mechanism available in the current environment. Do not claim a provider or daemon exists when it has not been checked.
4. Separate detection from execution. Preserve the full predicate and avoid broad polling when a supported event filter can express it.
5. Make actions idempotent, bounded, observable, and safe to retry. Define timeouts, backoff, duplicate handling, and a kill or disable path.
6. Keep credentials out of scripts and logs. Use the environment's approved secret store and least privilege.
7. Test one dry run, verify the saved configuration, and distinguish configured, triggered, delivered, and failed states.
8. Report the schedule or trigger, execution target, permissions, monitoring method, and how the user can disable it.

## Safety
Unattended actions must not silently send messages, modify accounts, spend money, or delete data. Ask for missing information when it changes scope or consequence.
