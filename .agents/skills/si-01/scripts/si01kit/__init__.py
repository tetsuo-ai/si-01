"""si01kit: the production side of the SI-01 kit.

The modules turn a song into a finished film with whatever tools a person has: a film folder that holds the state,
approvals before anything is spent, connectors to hosted models, a paste path for apps with no API, and the cut,
words, checks and delivery on any computer with ffmpeg. Standard library only. The contract is the build spec that
ships as references/film.md.
"""

__all__ = ["out", "media", "film", "keys", "profile"]
