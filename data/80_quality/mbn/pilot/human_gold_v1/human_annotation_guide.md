# Human Gold V1 annotation guide

## Scope and independence

This is a life-only, frozen 20-article review packet. Read the source article and make an independent judgment. Do not use external search or ask whether a provider would resolve a name. This packet is not sufficient to judge final performance for culture/event-heavy articles; a later combined life + culture benchmark is required.

## Article grain and mention grain

Complete one article-review row per article. Add one mention-table row for each supported culture-key mention. If an article has no supported mention, add no NONE row; record absence only in the article review. Allowed article status values after review are NOT_REVIEWED, REVIEWED, and NEEDS_RECHECK.

## Ontology

- PLACE_POI: a specific identifiable place or business that could reasonably be a real-world entity. Do not use this for a generic area.
- VENUE: a physical facility primarily functioning as a cultural or event venue, such as a theater, museum, gallery, arts center, performance hall, exhibition facility, or cultural center.
- AREA: an administrative or geographic context such as city, district, dong, neighborhood, province, or region. It is context; a standalone map pin is normally false.
- EVENT: a named, bounded occurrence such as a festival, fair, exhibition event, performance occurrence, popup, or cultural program. Distinguish an actual occurrence from only a work or title.
- CULTURE_TOPIC: a cultural subject or theme that is not itself a resolvable place or event.
- PRODUCT: food, ticketable item, merchandise, or another commercial/content object that is not a place.
- BRAND: a brand or organization when used as the entity itself rather than a particular physical branch.
- OUTBOUND_LINK: an article-supported external destination or reference URL of downstream relevance.

## Boundary decisions

AREA is geographic context, whereas PLACE_POI is a specific identifiable place. VENUE is a facility; EVENT is the bounded happening hosted or occurring there. A brand name is not automatically a physical branch, and a product is not a place.

## Mention span and evidence

Copy the exact supported entity span only. Do not include unrelated following words. Do not calculate character offsets. Every mention must include articleId, evidenceBlockIndex, and an evidenceText excerpt that comes from that frozen body block. Rows without traceable evidence are not eligible for later metric computation.

## Resolution and map judgments

Judge what the article supports, not whether an external provider might find it. expectedShouldResolve asks whether the supported entity is appropriate for later resolution. expectedShouldMap asks whether it could be appropriate for a downstream map object. PLACE_POI and VENUE are usually resolvable and potentially mappable; EVENT can be potentially resolvable/mappable when supported; AREA is normally not a standalone map pin; PRODUCT, BRAND, and CULTURE_TOPIC are normally not map pins. These are reviewer instructions, not prefilled values.

## Negative-control rule

For a source article with no supported culture key, do not create a NONE mention. Leave the mention table without a row for that article and record the article-level absence judgment.
