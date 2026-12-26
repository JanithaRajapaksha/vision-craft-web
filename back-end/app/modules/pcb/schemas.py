"""PCB Module Pydantic Schemas."""
from decimal import Decimal
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class DrillHole(BaseModel):
    x: float
    y: float
    diameter_mm: float


class CopperPad(BaseModel):
    x: float
    y: float
    shape: str
    size_x: float
    size_y: float


class PCBAnalysisPublicResponse(BaseModel):
    """Public/customer PCB analysis response: strictly NO price, rate, cost, or formula fields."""
    board_name: str
    width_mm: float
    length_mm: float
    thickness_mm: float
    area_cm2: float
    layer_count: int
    hole_count: int
    top_pad_count: int
    bottom_pad_count: int
    identified_layers: Dict[str, str]
    drills: List[DrillHole] = Field(default_factory=list)
    top_pads: List[CopperPad] = Field(default_factory=list)
    bottom_pads: List[CopperPad] = Field(default_factory=list)
    top_layer_image_base64: Optional[str] = None
    bottom_layer_image_base64: Optional[str] = None
    outline_layer_image_base64: Optional[str] = None
    drill_layer_image_base64: Optional[str] = None
    drill_drawing_layer_image_base64: Optional[str] = None
    slot_count: Optional[int] = 0


class PCBAnalysisResponse(PCBAnalysisPublicResponse):
    """Founder/staff PCB analysis response including internal milling rate and suggested price."""
    rate_per_cm2_lkr: Decimal
    calculated_price_lkr: Decimal
    suggested_price_lkr: Decimal
    formula_applied: str


class PCBQuotationRequest(BaseModel):
    board_name: str = Field(..., max_length=200)
    customer_name: str = Field(..., min_length=2, max_length=150)
    customer_phone: Optional[str] = Field(None, max_length=50)
    customer_email: Optional[str] = Field(None, max_length=150)
    width_mm: float = Field(..., gt=0)
    length_mm: float = Field(..., gt=0)
    area_cm2: float = Field(..., gt=0)
    layer_count: int = Field(default=1, ge=1, le=1)  # Strictly single-sided PCB
    thickness_mm: float = Field(default=1.6, gt=0)
    solder_mask_color: str = Field(default="Bare Copper CNC", max_length=50)
    quantity: int = Field(default=1, ge=1, le=5000)
    rate_per_cm2_lkr: Optional[Decimal] = None
    unit_price_lkr: Optional[Decimal] = None
    notes: Optional[str] = None
    created_by_partner: Optional[str] = "Janitha"


class PCBOrderRequest(BaseModel):
    board_name: str = Field(..., max_length=200)
    customer_name: str = Field(..., min_length=2, max_length=150)
    customer_phone: Optional[str] = Field(None, max_length=50)
    customer_email: Optional[str] = Field(None, max_length=150)
    width_mm: float = Field(..., gt=0)
    length_mm: float = Field(..., gt=0)
    area_cm2: float = Field(..., gt=0)
    layer_count: int = Field(default=1, ge=1, le=1)  # Strictly single-sided PCB
    thickness_mm: float = Field(default=1.6, gt=0)
    solder_mask_color: str = Field(default="Bare Copper CNC", max_length=50)
    quantity: int = Field(default=1, ge=1, le=5000)
    unit_price_lkr: Optional[Decimal] = None
    assigned_partner: Optional[str] = "Janitha"
    notes: Optional[str] = None


class UpdateMillingRateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    rate_per_cm2_lkr: Decimal = Field(..., gt=0, alias="milling_rate_per_cm2_lkr")


class MillingRateResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    rate_per_cm2_lkr: Decimal
    milling_rate_per_cm2_lkr: Optional[Decimal] = None
    manufacturing_mode: str = "Single-Sided CNC Copper-Clad Board Milling"
    description: Optional[str] = None
    updated_at: Optional[Any] = None
    updated_by: Optional[str] = None


class GeneratePCBSTLRequest(BaseModel):
    width_mm: float = Field(..., gt=0)
    length_mm: float = Field(..., gt=0)
    thickness_mm: float = Field(default=1.6, gt=0)
    drills: Optional[List[Dict[str, Any]]] = None
    pads: Optional[List[Dict[str, Any]]] = None

