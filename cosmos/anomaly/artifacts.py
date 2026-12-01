"""Instrumental artifact templates for TESS/Kepler."""

from typing import List, Dict, Any, Optional
import numpy as np
from dataclasses import dataclass
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ArtifactTemplate:
    name: str
    description: str
    template: np.ndarray  # 1D array of flux variation pattern
    timescale: float  # characteristic timescale in hours
    amplitude_range: tuple  # (min, max) relative amplitude
    metadata: Dict

class ArtifactTemplateLibrary:
    """Library of known instrumental artifact templates for TESS/Kepler."""
    
    def __init__(self):
        self.templates: Dict[str, ArtifactTemplate] = {}
        self._load_builtin_templates()
    
    def _load_builtin_templates(self):
        """Load built-in TESS/Kepler artifact templates."""
        
        # 1. TESS scattered light (sudden flux jumps at orbit boundaries)
        self.templates['tess_scattered_light'] = ArtifactTemplate(
            name='tess_scattered_light',
            description='Scattered light from Earth/Moon at orbit boundaries',
            template=self._generate_scattered_light_template(),
            timescale=2.0,  # hours
            amplitude_range=(0.001, 0.01),
            metadata={'mission': 'TESS', 'source': 'earth_shine', 'cadence': '2min'}
        )
        
        # 2. TESS momentum dumps (sudden pointing changes)
        self.templates['tess_momentum_dump'] = ArtifactTemplate(
            name='tess_momentum_dump',
            description='Momentum dump causing sudden pointing offset',
            template=self._generate_momentum_dump_template(),
            timescale=0.5,  # hours
            amplitude_range=(0.0005, 0.005),
            metadata={'mission': 'TESS', 'source': 'momentum_dump', 'cadence': '2min'}
        )
        
        # 3. Kepler thruster firings
        self.templates['kepler_thruster'] = ArtifactTemplate(
            name='kepler_thruster',
            description='Kepler thruster firing causing pointing drift',
            template=self._generate_thruster_template(),
            timescale=0.25,  # hours
            amplitude_range=(0.0001, 0.001),
            metadata={'mission': 'Kepler', 'source': 'thruster', 'cadence': '30min'}
        )
        
        # 4. Cosmic ray hits (sudden single-point spikes)
        self.templates['cosmic_ray'] = ArtifactTemplate(
            name='cosmic_ray',
            description='Cosmic ray hit on detector',
            template=self._generate_cosmic_ray_template(),
            timescale=0.001,  # single cadence
            amplitude_range=(0.01, 1.0),
            metadata={'mission': 'both', 'source': 'cosmic_ray', 'cadence': 'any'}
        )
        
        # 5. Thermal breathing (focus changes)
        self.templates['thermal_breathing'] = ArtifactTemplate(
            name='thermal_breathing',
            description='Focus changes due to thermal cycling',
            template=self._generate_thermal_template(),
            timescale=24.0,  # hours
            amplitude_range=(0.0001, 0.002),
            metadata={'mission': 'both', 'source': 'thermal', 'cadence': 'any'}
        )
        
        # 6. Reaction wheel noise (periodic)
        self.templates['reaction_wheel'] = ArtifactTemplate(
            name='reaction_wheel',
            description='Reaction wheel harmonic noise',
            template=self._generate_reaction_wheel_template(),
            timescale=1.0,  # hours
            amplitude_range=(0.00001, 0.0001),
            metadata={'mission': 'TESS', 'source': 'reaction_wheel', 'cadence': '2min'}
        )
    
    def _generate_scattered_light_template(self) -> np.ndarray:
        """Generate scattered light template (sudden flux increase at orbit boundary)."""
        t = np.linspace(0, 2, 200)  # 2 hours
        # Step function + exponential decay
        template = np.zeros_like(t)
        step_idx = len(t) // 2
        template[step_idx:] = 1 - np.exp(-(t[step_idx:] - t[step_idx]) / 0.5)
        return template
    
    def _generate_momentum_dump_template(self) -> np.ndarray:
        """Generate momentum dump template (sudden offset + recovery)."""
        t = np.linspace(0, 0.5, 50)  # 30 minutes
        template = np.zeros_like(t)
        step = len(t) // 4
        template[step:step+5] = 1.0  # sudden offset
        template[step+5:] = np.exp(-(t[step+5:] - t[step+5]) / 0.1)
        return template
    
    def _generate_thruster_template(self) -> np.ndarray:
        """Generate Kepler thruster firing template."""
        t = np.linspace(0, 0.25, 25)  # 15 minutes
        template = np.zeros_like(t)
        step = len(t) // 3
        template[step:step+3] = 1.0
        template[step+3:] = np.exp(-(t[step+3:] - t[step+3]) / 0.05)
        return template
    
    def _generate_cosmic_ray_template(self) -> np.ndarray:
        """Generate cosmic ray template (single point spike)."""
        t = np.array([0])
        return np.array([1.0])
    
    def _generate_thermal_template(self) -> np.ndarray:
        """Generate thermal breathing template."""
        t = np.linspace(0, 24, 240)  # 24 hours
        template = 0.5 * (1 + np.sin(2 * np.pi * t / 12))  # 12-hour period
        return template
    
    def _generate_reaction_wheel_template(self) -> np.ndarray:
        """Generate reaction wheel harmonic template."""
        t = np.linspace(0, 1, 100)  # 1 hour
        template = 0.5 * np.sin(2 * np.pi * t * 10)  # 10 cycles/hour
        return template
    
    def match(self, flux: np.ndarray, time: np.ndarray, 
              min_correlation: float = 0.7) -> List[Dict]:
        """Match light curve against all templates."""
        matches = []
        
        for name, template in self.templates.items():
            # Cross-correlation
            corr = np.correlate(flux - np.median(flux), template.template, mode='valid')
            max_corr = np.max(corr) / (np.std(flux) * np.std(template.template) * len(template.template))
            
            if max_corr >= min_correlation:
                idx = np.argmax(corr)
                matches.append({
                    'template': name,
                    'correlation': float(max_corr),
                    'time_index': int(idx),
                    'amplitude_estimate': float(np.std(flux) * max_corr),
                })
        
        return matches
    
    def add_custom_template(self, name: str, template: np.ndarray, 
                           timescale: float, amplitude_range: tuple, 
                           metadata: Dict) -> None:
        """Add custom artifact template."""
        self.templates[name] = ArtifactTemplate(
            name=name,
            description=metadata.get('description', 'Custom template'),
            template=template,
            timescale=timescale,
            amplitude_range=amplitude_range,
            metadata=metadata,
        )
    
    def get_template(self, name: str) -> Optional[ArtifactTemplate]:
        return self.templates.get(name)
    
    def list_templates(self) -> List[str]:
        return list(self.templates.keys())