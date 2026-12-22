"""Record normalization derived strictly from binary plugin data and resolved keywords."""

from __future__ import annotations

from discovery.models import LoadOrderEntry
from parser.formid_resolver import FormIdResolver
from parser.models import NormalizedRecord, RawRecord, ResolvedEffect

# Documented Skyrim SE/AE WEAP DNAM animation_type byte values
WEAPON_ANIM_TYPE_MAP = {
    0: "hand_to_hand",
    1: "sword",
    2: "dagger",
    3: "war_axe",
    4: "mace",
    5: "greatsword",
    6: "battleaxe",
    7: "bow",
    8: "staff",
    9: "crossbow",
}

# Documented Skyrim SE/AE BIPED body slot flags (BOD2/BODT)
SLOT_HEAD = 0x00000001
SLOT_HAIR = 0x00000002
SLOT_BODY = 0x00000004
SLOT_HANDS = 0x00000008
SLOT_FOREARMS = 0x00000010
SLOT_AMULET = 0x00000020
SLOT_RING = 0x00000040
SLOT_FEET = 0x00000080
SLOT_CIRCLET = 0x00001000
SLOT_SHIELD = 0x00000200

ARMOR_TYPE_MAP = {
    0: "light",
    1: "heavy",
    2: "clothing",
}

# ALCH ENIT flag bits
ALCH_FLAG_FOOD = 0x00000002
ALCH_FLAG_POISON = 0x00020000


def _classify_weapon(raw: RawRecord, keywords: set[str]) -> tuple[str, str]:
    anim_type = raw.fields.get("anim_type")
    category = WEAPON_ANIM_TYPE_MAP.get(anim_type, "weapon")
    # Distinguish warhammer vs battleaxe using discovered KYWD editor ID if present.
    if category == "battleaxe" and any("warhammer" in k for k in keywords):
        category = "warhammer"
    if category == "weapon":
        for k in keywords:
            if "greatsword" in k:
                category = "greatsword"
                break
            if "warhammer" in k:
                category = "warhammer"
                break
            if "battleaxe" in k:
                category = "battleaxe"
                break
            if "waraxe" in k:
                category = "war_axe"
                break
            if "dagger" in k:
                category = "dagger"
                break
            if "mace" in k:
                category = "mace"
                break
            if "crossbow" in k:
                category = "crossbow"
                break
            if "bow" in k:
                category = "bow"
                break
            if "staff" in k:
                category = "staff"
                break
            if "sword" in k:
                category = "sword"
                break
    return category, ""


def _classify_ammo(raw: RawRecord, keywords: set[str]) -> tuple[str, str]:
    edid_low = raw.editor_id.lower()
    if any("bolt" in k for k in keywords) or "bolt" in edid_low:
        return "bolt", ""
    return "arrow", ""


def _classify_armor(raw: RawRecord, keywords: set[str]) -> tuple[str, str]:
    body_slots = int(raw.fields.get("body_slots", 0))
    armor_type_raw = raw.fields.get("armor_type", 2)
    subcategory = ARMOR_TYPE_MAP.get(armor_type_raw, "clothing")

    # Determine slot strictly from BOD2/BODT bitmask + discovered keywords.
    if body_slots & SLOT_SHIELD or any("shield" in k for k in keywords):
        return "shield", subcategory
    if body_slots & SLOT_CIRCLET or any("circlet" in k for k in keywords):
        return "circlet", subcategory
    if body_slots & SLOT_RING or any("ring" in k for k in keywords):
        return "ring", subcategory
    if body_slots & SLOT_AMULET or any("necklace" in k or "amulet" in k for k in keywords):
        return "necklace", subcategory
    if body_slots & SLOT_BODY:
        return "cuirass", subcategory
    if body_slots & (SLOT_HANDS | SLOT_FOREARMS):
        return "gauntlets", subcategory
    if body_slots & SLOT_FEET:
        return "boots", subcategory
    if body_slots & (SLOT_HEAD | SLOT_HAIR):
        return "helmet", subcategory
    return "armour", subcategory


def _classify_alchemy(raw: RawRecord) -> tuple[str, str]:
    flags = int(raw.fields.get("enit_flags", 0))
    if flags & ALCH_FLAG_POISON:
        return "poison", "poison"
    if flags & ALCH_FLAG_FOOD:
        return "food", "food"
    return "potion", "potion"


def _classify_misc(raw: RawRecord, keywords: set[str]) -> tuple[str, str]:
    edid_low = raw.editor_id.lower()
    name_low = raw.full_name.lower()
    if edid_low == "gold001" or "currency" in keywords or any("coin" in k for k in keywords):
        return "currency", "gold"
    if "lockpick" in edid_low or name_low == "lockpick":
        return "lockpick", "tool"
    if any(
        token in k
        for k in keywords
        for token in ("ingot", "ore", "leather", "hide", "pelts", "gem", "material", "smith", "crafting", "claw")
    ):
        return "crafting_material", "material"
    return "misc", ""


def _classify_record(raw: RawRecord, keywords: set[str]) -> tuple[str, str]:
    sig = raw.signature
    if sig == "WEAP":
        return _classify_weapon(raw, keywords)
    if sig == "AMMO":
        return _classify_ammo(raw, keywords)
    if sig == "ARMO":
        return _classify_armor(raw, keywords)
    if sig == "ALCH":
        return _classify_alchemy(raw)
    if sig == "INGR":
        return "ingredient", ""
    if sig == "SLGM":
        return "soul_gem", ""
    if sig == "MISC":
        return _classify_misc(raw, keywords)
    if sig == "KEYM":
        return "key", ""
    if sig == "SCRL":
        return "scroll", ""
    if sig == "BOOK":
        teaches = raw.fields.get("book_flags", 0) & 0x04
        return ("spell_tome" if teaches else "book"), ""
    if sig == "SPEL":
        spell_type = raw.fields.get("spell_type", 0)
        mapping = {0: "spell", 1: "disease", 2: "power", 3: "lesser_power", 4: "ability", 10: "voice"}
        return mapping.get(spell_type, "spell"), ""
    if sig == "SHOU":
        return "shout", ""
    if sig == "WOOP":
        return "word_of_power", ""
    if sig == "PERK":
        return "perk", ""
    if sig == "NPC_":
        return "npc", ""
    if sig == "CELL":
        is_interior = bool(raw.fields.get("cell_flags", 0) & 0x0001)
        return "cell", ("interior" if is_interior else "exterior")
    if sig == "WTHR":
        return "weather", ""
    if sig == "MGEF":
        return "magic_effect", ""
    if sig == "KYWD":
        return "keyword", ""
    return sig.lower(), ""


def normalize_records(
    raw_records_by_plugin: list[tuple[LoadOrderEntry, list[RawRecord]]],
    resolver: FormIdResolver,
) -> list[NormalizedRecord]:
    """Resolve FormIDs, keywords, magic effects, and winning overrides across all plugins.

    First pass indexes resolved `KYWD` EditorIDs and `MGEF` display names dynamically
    so second pass enriches items, armour, spells, and alchemy ingredients without
    any hardcoded game data.
    """
    keyword_map: dict[str, str] = {}
    mgef_name_map: dict[str, str] = {}

    # Pass 1: discover keywords & magic effects dynamically
    for entry, records in raw_records_by_plugin:
        pname = entry.header.filename
        for rec in records:
            if rec.signature not in {"KYWD", "MGEF"}:
                continue
            res = resolver.resolve(pname, rec.raw_form_id)
            if not res.resolved:
                continue
            if rec.signature == "KYWD" and rec.editor_id:
                keyword_map[res.resolved_form_id] = rec.editor_id.lower()
            elif rec.signature == "MGEF":
                label = rec.full_name or rec.editor_id
                if label:
                    mgef_name_map[res.resolved_form_id] = label

    # Pass 2: normalize gameplay records & resolve winning overrides
    resolved_by_fid: dict[str, NormalizedRecord] = {}
    unresolved_records: list[NormalizedRecord] = []

    for entry, records in raw_records_by_plugin:
        pname = entry.header.filename
        ptype = entry.header.plugin_type
        for rec in records:
            if rec.signature == "KYWD":
                continue
            res = resolver.resolve(pname, rec.raw_form_id)

            # Resolve keywords dynamically for this record
            resolved_keywords: set[str] = set()
            for kw_raw in rec.keyword_raw_ids:
                kw_res = resolver.resolve(pname, kw_raw)
                if kw_res.resolved and kw_res.resolved_form_id in keyword_map:
                    resolved_keywords.add(keyword_map[kw_res.resolved_form_id])

            # Resolve magic effects dynamically for ALCH / INGR / SPEL
            resolved_effects: list[ResolvedEffect] = []
            for eff in rec.effects:
                eff_res = resolver.resolve(pname, eff["raw_effect_id"])
                eff_name = mgef_name_map.get(eff_res.resolved_form_id, "") if eff_res.resolved else ""
                resolved_effects.append(
                    ResolvedEffect(
                        effect_form_id=eff_res.resolved_form_id,
                        effect_name=eff_name or (f"Unresolved ({eff['raw_effect_id']:08X})" if not eff_res.resolved else eff_res.resolved_form_id),
                        magnitude=float(eff["magnitude"]),
                        area=int(eff["area"]),
                        duration=int(eff["duration"]),
                        resolved=eff_res.resolved,
                    )
                )

            category, subcategory = _classify_record(rec, resolved_keywords)
            display_name = rec.full_name.strip() or rec.editor_id.strip() or f"[{rec.signature} {res.original_form_id}]"

            metadata: dict[str, object] = {}
            if resolved_keywords:
                metadata["keywords"] = sorted(resolved_keywords)
            for meta_key in (
                "body_slots",
                "armor_type",
                "anim_type",
                "ammo_flags",
                "enit_flags",
                "soul_capacity",
                "contained_soul",
                "spell_type",
                "npc_flags",
                "cell_flags",
                "perk_playable",
                "translation",
                "dragon_text",
                "base_cost",
            ):
                if meta_key in rec.fields:
                    metadata[meta_key] = rec.fields[meta_key]

            if "words" in rec.fields:
                resolved_words = []
                for w in rec.fields["words"]:
                    wres = resolver.resolve(pname, w["word_raw_id"])
                    resolved_words.append(
                        {
                            "word_form_id": wres.resolved_form_id,
                            "resolved": wres.resolved,
                            "recovery_time": w["recovery_time"],
                        }
                    )
                metadata["words"] = resolved_words

            norm = NormalizedRecord(
                resolved_form_id=res.resolved_form_id,
                original_form_id=res.original_form_id,
                record_type=rec.signature,
                category=category,
                subcategory=subcategory,
                display_name=display_name,
                editor_id=rec.editor_id,
                source_plugin=res.owning_plugin if res.resolved else pname,
                winning_plugin=pname,
                plugin_type=ptype,
                load_order_prefix=res.load_order_prefix,
                load_order_index=entry.load_order_index,
                resolved=res.resolved,
                resolution_note=res.note,
                description=rec.description,
                damage=rec.fields.get("damage"),
                armor_rating=rec.fields.get("armor_rating"),
                weight=rec.fields.get("weight"),
                value=rec.fields.get("value"),
                speed=rec.fields.get("speed"),
                reach=rec.fields.get("reach"),
                crit_damage=rec.fields.get("crit_damage"),
                spell_cost=rec.fields.get("spell_cost"),
                actor_level=rec.fields.get("actor_level"),
                metadata=metadata,
                effects=resolved_effects,
            )

            if res.resolved:
                # Later plugin in load order overrides earlier record cleanly.
                existing = resolved_by_fid.get(res.resolved_form_id)
                if existing is not None:
                    # Preserve non-empty display name/description if override left it blank.
                    if not rec.full_name and existing.display_name:
                        norm.display_name = existing.display_name
                    if not norm.description and existing.description:
                        norm.description = existing.description
                    norm.source_plugin = existing.source_plugin
                resolved_by_fid[res.resolved_form_id] = norm
            else:
                unresolved_records.append(norm)

    return list(resolved_by_fid.values()) + unresolved_records
