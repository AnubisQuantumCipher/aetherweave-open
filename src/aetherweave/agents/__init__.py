"""Agent swarm (Director + specialized sub-agents). Rules-first with optional LLM enhancement."""
from __future__ import annotations

from .achievement_notifier_agent import AchievementNotifierAgent
from .aspirations_agent import AspirationsAgent
from .base import AgentBase, LifeAgent, RngFactory
from .biology import BiologyAgent
from .career import CareerAgent
from .career_catalog_agent import CareerCatalogExpansionAgent
from .children_growth_agent import ChildrenGrowthAgent
from .clock_agent import ClockAgent
from .coherence_agent import CoherenceAgent
from .consequence import ConsequenceAgent
from .coping_cascade_agent import CopingCascadeAgent
from .crime_agent import CrimeAgent
from .cultural_event_agent import CulturalEventAgent
from .dating_agent import DatingAgent
from .education_agent import EducationAgent
from .emotion_agent import EmotionAgent
from .events_curator import EventCuratorAgent
from .fame_agent import FameAgent
from .family import FamilyAgent
from .finances_agent import FinancesAgent
from .fog_of_self import FogOfSelfAgent
from .funeral_agent import FuneralAgent
from .grief_agent import GriefAgent
from .habituation_agent import HabituationAgent
from .inner_voice import InnerVoiceAgent
from .health_screening_agent import HealthScreeningAgent
from .hobbies_agent import HobbiesAgent
from .legacy import LegacyAgent, Ribbon, load_ribbon_catalog
from .memory import MemoryAgent
from .mentor_agent import MentorAgent
from .narrative_weaver import NarrativeWeaver, NarratorClient
from .news_agent import NewsAgent
from .npc_background_agent import NpcBackgroundAgent
from .npc_cognition import NpcCognitionAgent
from .pandemic_agent import PandemicAgent
from .pets_agent import PetsAgent
from .religion_agent import ReligionAgent
from .secrets_agent import SecretsAgent
from .skill_ladder_agent import SkillLadderAgent
from .social import SocialAgent
from .storyteller import CassandraClassic, PhoebeChillax, RandyRandom, Storyteller
from .stress import StressAgent
from .substance_agent import SubstanceAgent
from .therapy_agent import TherapyAgent
from .travel_agent import TravelAgent
from .volunteer_agent import VolunteerAgent
from .wedding_agent import WeddingAgent
from .world import WorldAgent

__all__ = [
    "AchievementNotifierAgent",
    "AgentBase",
    "AspirationsAgent",
    "BiologyAgent",
    "CareerAgent",
    "CareerCatalogExpansionAgent",
    "CassandraClassic",
    "ChildrenGrowthAgent",
    "ClockAgent",
    "CoherenceAgent",
    "ConsequenceAgent",
    "CopingCascadeAgent",
    "CrimeAgent",
    "CulturalEventAgent",
    "DatingAgent",
    "EducationAgent",
    "EmotionAgent",
    "EventCuratorAgent",
    "FameAgent",
    "FamilyAgent",
    "FinancesAgent",
    "FogOfSelfAgent",
    "FuneralAgent",
    "GriefAgent",
    "HabituationAgent",
    "HealthScreeningAgent",
    "InnerVoiceAgent",
    "HobbiesAgent",
    "LegacyAgent",
    "LifeAgent",
    "MemoryAgent",
    "MentorAgent",
    "NarrativeWeaver",
    "NarratorClient",
    "NewsAgent",
    "NpcBackgroundAgent",
    "NpcCognitionAgent",
    "PandemicAgent",
    "PetsAgent",
    "PhoebeChillax",
    "RandyRandom",
    "ReligionAgent",
    "Ribbon",
    "RngFactory",
    "SecretsAgent",
    "SkillLadderAgent",
    "SocialAgent",
    "Storyteller",
    "StressAgent",
    "SubstanceAgent",
    "TherapyAgent",
    "TravelAgent",
    "VolunteerAgent",
    "WeddingAgent",
    "WorldAgent",
    "load_ribbon_catalog",
]
