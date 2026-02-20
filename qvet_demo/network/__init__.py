"""Low-latency corridor gossip and graceful coordination fallback."""

from qvet_demo.network.coordination import CoordinationMode, PeerStateTable
from qvet_demo.network.gossip import UdpGossipNode
from qvet_demo.network.messages import CorridorSyncMessage

__all__ = ["CoordinationMode", "CorridorSyncMessage", "PeerStateTable", "UdpGossipNode"]
