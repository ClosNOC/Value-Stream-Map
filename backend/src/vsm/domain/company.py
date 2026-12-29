"""Relationships between value streams: the company-wide picture.

Tag X for the structure. The concepts are the reference's: support streams
enable customer-facing ones, a segment is part of a larger stream, and an
extended stream reaches upstream and downstream [CH1 p.1-2; CH2 p.4].
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from vsm.domain.quantities import Strict


class LinkKind(StrEnum):
    TRIGGERS = "Triggers"  # the deliverable of one stream starts the other
    SUPPLIES = "Supplies"  # one stream provides goods or information the other consumes
    SUPPORTS = "Supports"  # a value-enabling stream serves another stream
    SEGMENT_OF = "SegmentOf"  # one stream is a portion of the other


class StreamLink(Strict):
    id: str = Field(min_length=1)
    from_model_id: str = Field(min_length=1)
    to_model_id: str = Field(min_length=1)
    kind: LinkKind
    description: str = ""

    @model_validator(mode="after")
    def _two_streams(self) -> StreamLink:
        if self.from_model_id == self.to_model_id:
            raise ValueError("a link connects two different value streams")
        return self
