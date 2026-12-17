"""Initial seed knowledge graph for SUTRA-Corp (only populates when disk store is empty)."""
from __future__ import annotations

from app.core.vault_router import MemoryMappedVaultRouter


SEED_NODES = [
    ("speed_of_light", "299792458", "M_PER_S", "USER_PIN", "Exact SI speed of light c in vacuum (m/s)"),
    ("earth_gravity", "9.80665", "M_PER_S2", "USER_PIN", "Standard gravitational acceleration g (m/s^2)"),
    ("prana_mobile_ram_cap", "64", "COUNT", "USER_PIN", "PRANA-M mobile peak memory ceiling (64 MB)"),
    ("prana_thermal_wall_c", "41.0", "KELVIN", "USER_PIN", "PRANA-M passive smartphone chassis skin cap (41.0 C)"),
    ("prana_power_ceiling_w", "2.50", "WATT", "USER_PIN", "PRANA-M passive package continuous thermal limit (2.50 W at 30C)"),
    ("battery_pack_energy_j", "64800", "JOULE", "USER_PIN", "Mobile 18.0 Wh Li-ion battery energy reserve (64800 J)"),
    ("sutra_server_nodes", "10000000", "COUNT", "USER_PIN", "SUTRA-10M server concept node capacity (10M nodes)"),
    ("sutra_server_edges", "100000000", "COUNT", "USER_PIN", "SUTRA-10M 4-byte packed CSR directed edge capacity"),
    ("thermal_chassis_tc_s", "242", "SEC", "HW_SENSOR", "Mobile Cauer 2-pole chassis thermal time constant (242 s)"),
    ("hbm4_stack_power_w", "14.07", "WATT", "HW_SENSOR", "Server HBM4 Logic Base Die stack thermal dissipation (14.07 W)"),
    ("unit_price_gpu_node", "19.99", "USD", "USER_PIN", "Verified catalog unit price ($19.99 USD)"),
    ("order_qty_default", "3", "COUNT", "USER_PIN", "Verified purchase quantity (3 units)"),
    ("invoice_total_usd", "59.97", "USD", "USER_PIN", "Verified invoice total (19.99 * 3 = 59.97 USD, 0 ULP)"),
]

SEED_EDGES = [
    ("prana_power_ceiling_w", "prana_thermal_wall_c", "CONSTRAINS"),
    ("thermal_chassis_tc_s", "prana_thermal_wall_c", "CAUSES"),
    ("battery_pack_energy_j", "prana_power_ceiling_w", "DEPENDS_ON"),
    ("sutra_server_nodes", "sutra_server_edges", "SUBSYSTEM_OF"),
    ("unit_price_gpu_node", "invoice_total_usd", "DERIVES"),
    ("order_qty_default", "invoice_total_usd", "EQUALS_PRODUCT"),
]


def ensure_seed_data(vault: MemoryMappedVaultRouter) -> bool:
    """Seeds persistent mmap vault only on first boot so existing verified memory is preserved."""
    if vault.node_count > 0:
        return False
    for subj, val, unit, tier, summary in SEED_NODES:
        vault.upsert_concept(
            subject=subj,
            value=val,
            unit=unit,
            source_tier=tier,
            summary=summary,
        )
    for src, tgt, rel in SEED_EDGES:
        vault.add_edge(src, tgt, rel)
    return True
