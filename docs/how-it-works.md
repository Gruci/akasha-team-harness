**English** · [한국어](how-it-works.ko.md)

# How Akasha works

An administrator [sets up Akasha](../README.md#set-up-a-repository) once. After [installing it](../README.md#join-a-team), open the team’s repository in Claude Code or Codex.

## Build your first feature

Describe what you need in chat.

> Add [feature]. If [condition], it should [result].

Review the preview and ask for corrections. When it looks right, say **“Go ahead with this preview.”**

The AI builds and tests what you approved. Recording [team knowledge](team-knowledge.md#store-one-concept) is optional. The agent judges which rules are reusable and can link their scope and exceptions to code and tests.

## Use a decision again

For new or updated records, Akasha verifies that the affected tests ran and passed in a required check. After the merge, try asking in a new conversation.

> Does the existing rule for [business term] apply to [new feature]? Check its scope and exceptions against the code and tests.

Akasha compares conditions, aliases and linked files, including spelling variants that differ in spacing or case. The agent can try other words and follow a screen or test back to its rule. It checks actual inputs and a contrasting example before asking about any unresolved difference in the outcome. Guessed synonyms stay in the current search. Confirmed aliases can be included in the usual preview and review.

If the rule fits, ask the agent to reuse the code and add a test for the new feature. An administrator must handle [changes to a rule’s outcome or scope](team-knowledge.md#change-an-existing-record).

[Installation](../README.md#get-started) · [Team knowledge](team-knowledge.md#store-one-concept) · [Technical guides](README.md)
