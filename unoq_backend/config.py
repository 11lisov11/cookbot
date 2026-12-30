from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CookBot"
    api_title: str = "CookBot API"
    mode: Literal["simulator", "hardware"] = Field(
        default="simulator", alias="COOKBOT_MODE"
    )
    mega_transport: Literal[
        "fake", "fake_tcp", "serial", "bluetooth_rfcomm", "bridge", "bridge_sim"
    ] = Field(default="fake", alias="COOKBOT_MEGA_TRANSPORT")
    camera: Literal["mock", "libcamera", "disabled", "usb", "sample", "pc"] = Field(
        default="mock", alias="COOKBOT_CAMERA"
    )
    camera_device: str = Field(default="", alias="COOKBOT_CAMERA_DEVICE")
    auto_a4: bool = Field(default=False, alias="COOKBOT_AUTO_A4")
    cup_profile: Literal["off", "cylinder_95x82"] = Field(
        default="off", alias="COOKBOT_CUP_PROFILE"
    )
    camera_width: int = Field(
        default=1280, ge=160, le=4096, alias="COOKBOT_CAMERA_WIDTH"
    )
    camera_height: int = Field(
        default=720, ge=120, le=4096, alias="COOKBOT_CAMERA_HEIGHT"
    )
    orientation: Literal["0", "90", "180", "270"] = Field(
        default="0", alias="COOKBOT_ORIENTATION"
    )
    table_path: Path = Field(
        default=Path("data/table.json"), alias="COOKBOT_TABLE_PATH"
    )
    lens_path: Path | None = Field(default=None, alias="COOKBOT_LENS_PATH")
    observation_token: str | None = Field(
        default=None, alias="COOKBOT_OBSERVATION_TOKEN"
    )
    observation_session: str | None = Field(
        default=None, alias="COOKBOT_OBSERVATION_SESSION"
    )
    ai: Literal["mock", "openai_compatible", "disabled"] = Field(
        default="mock", alias="COOKBOT_AI"
    )
    bind: str = Field(default="127.0.0.1", alias="COOKBOT_BIND")
    port: int = Field(default=8000, alias="COOKBOT_PORT")
    fake_mega_host: str = Field(default="127.0.0.1", alias="COOKBOT_FAKE_MEGA_HOST")
    fake_mega_port: int = Field(default=8765, alias="COOKBOT_FAKE_MEGA_PORT")
    serial_port: str = Field(default="/dev/ttyACM0", alias="COOKBOT_SERIAL_PORT")
    serial_baud: int = Field(default=115200, alias="COOKBOT_SERIAL_BAUD")
    bluetooth_address: str | None = Field(
        default=None, alias="COOKBOT_BLUETOOTH_ADDRESS"
    )
    bluetooth_channel: int = Field(
        default=1, ge=1, le=30, alias="COOKBOT_BLUETOOTH_CHANNEL"
    )
    bluetooth_timeout_s: float = Field(
        default=3.0, ge=0.5, le=30.0, alias="COOKBOT_BLUETOOTH_TIMEOUT_S"
    )
    ai_base_url: str = Field(
        default="https://api.openai.com/v1", alias="COOKBOT_AI_BASE_URL"
    )
    ai_api_key: str | None = Field(default=None, alias="COOKBOT_AI_API_KEY")
    ai_model: str = Field(default="gpt-4o-mini", alias="COOKBOT_AI_MODEL")
    api_token: str | None = Field(default=None, alias="COOKBOT_API_TOKEN")
    hardware_configured: bool = Field(
        default=False, alias="COOKBOT_HARDWARE_CONFIGURED"
    )
    log_path: Path = Field(default=Path("logs/cookbot.jsonl"), alias="COOKBOT_LOG_PATH")
    recipes_dir: Path = Field(default=Path("recipes"), alias="COOKBOT_RECIPES_DIR")
    config_dir: Path = Field(default=Path("config"), alias="COOKBOT_CONFIG_DIR")
    calibration_path: Path = Field(
        default=Path("config/calibration.json"), alias="COOKBOT_CALIBRATION_PATH"
    )
    workspace_path: Path = Field(
        default=Path("config/workspace.yaml"), alias="COOKBOT_WORKSPACE_PATH"
    )
    hardware_readiness_path: Path = Field(
        default=Path("config/hardware_readiness.yaml"),
        alias="COOKBOT_HARDWARE_READINESS_PATH",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


def get_settings() -> Settings:
    return Settings()
