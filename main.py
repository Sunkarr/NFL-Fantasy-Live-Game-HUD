import os
import signal
import sys
import threading
import time
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional, Dict, Any, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Body, Response
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from src import __version__
from src.config import (
    LEAGUE_ID, TEAM_NAME, POLL_INTERVAL_SECONDS, HOST, PORT,
    STATIC_DIR, TEMPLATES_DIR
)
from src.ws_manager import ConnectionManager
from src.state_engine import HUDStateEngine

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("HUDServer")

# Initialize WebSocket Manager & State Engine
ws_manager = ConnectionManager()
engine = HUDStateEngine(ws_manager)

# Background Polling Task Loop
polling_task: Optional[asyncio.Task] = None


async def background_poller():
    """Continuously poll Sleeper and ESPN every POLL_INTERVAL_SECONDS."""
    while True:
        try:
            t0 = time.time()
            await engine.refresh_state()
            elapsed_ms = (time.time() - t0) * 1000.0
            logger.debug(f"HUD live polling cycle completed in {elapsed_ms:.1f}ms")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Error in background polling cycle: {e}")
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle startup and shutdown handler."""
    global polling_task
    logger.info("Initializing NFL Fantasy Live Game HUD...")
    try:
        await engine.initialize()
    except Exception as e:
        logger.warning(f"Engine bootstrap warning: {e}. Will retry during background polling.")

    logger.info(f"Starting background poller (Interval: {POLL_INTERVAL_SECONDS}s)...")
    polling_task = asyncio.create_task(background_poller())
    
    yield

    # Shutdown
    if polling_task:
        polling_task.cancel()
        try:
            await polling_task
        except asyncio.CancelledError:
            pass
    logger.info("HUD Server shut down gracefully.")


app = FastAPI(title="NFL Fantasy Live Game HUD", lifespan=lifespan)

# Mount Static Files (CSS, JS, Assets)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ==============================================================================
# Health & Status Endpoints
# ==============================================================================

@app.get("/health")
async def health():
    """Health check endpoint for native macOS app and monitoring."""
    return {"status": "ok", "version": __version__, "engine": "running"}


@app.get("/api/health")
async def api_health():
    """API health alias."""
    return {"status": "ok", "version": __version__, "engine": "running"}


# ==============================================================================
# HTTP Endpoints (HTML Pages)
# ==============================================================================

@app.get("/favicon.ico")
async def favicon():
    """Silence favicon 404s."""
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
async def get_index():
    """Redirect or serve overlay."""
    for candidate in [STATIC_DIR / "overlay.html", TEMPLATES_DIR / "overlay.html"]:
        if candidate.exists():
            return FileResponse(candidate)
    return HTMLResponse("<h1>NFL Fantasy Live Game HUD</h1><p>Navigate to <a href='/overlay'>/overlay</a> or <a href='/admin'>/admin</a></p>")


@app.get("/overlay", response_class=HTMLResponse)
async def get_overlay():
    """Full-screen transparent HUD overlay."""
    for candidate in [STATIC_DIR / "overlay.html", TEMPLATES_DIR / "overlay.html"]:
        if candidate.exists():
            return FileResponse(
                candidate,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}
            )
    raise HTTPException(status_code=404, detail="Overlay template not found.")


@app.get("/admin", response_class=HTMLResponse)
async def get_admin():
    """Control & Testing Dashboard."""
    admin_file = STATIC_DIR / "admin.html"
    if not admin_file.exists():
        raise HTTPException(status_code=404, detail="Admin panel file not found.")
    return FileResponse(
        admin_file,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}
    )


# ==============================================================================
# API Endpoints
# ==============================================================================

@app.get("/api/state")
async def get_state():
    """Get full JSON snapshot of current HUD state."""
    if not engine.current_state:
        await engine.refresh_state(is_initial=True)
    return engine.current_state.model_dump() if engine.current_state else {}


@app.post("/api/settings/league")
@app.post("/api/league")
async def set_league(
    league_id: str = Body(..., embed=True),
    platform: Optional[str] = Body(None, embed=True),
    season: Optional[str] = Body(None, embed=True),
    espn_s2: Optional[str] = Body(None, embed=True),
    espn_swid: Optional[str] = Body(None, embed=True)
):
    """Dynamically switch active League ID and Platform (Sleeper or ESPN)."""
    engine.set_league_id(
        league_id=league_id,
        platform=platform,
        season=season,
        espn_s2=espn_s2,
        espn_swid=espn_swid
    )
    await engine.refresh_state(is_initial=True)
    active_id = engine.espn.league_id if engine.platform == "espn" else engine.sleeper.league_id
    return {
        "status": "ok",
        "platform": engine.platform,
        "league_id": active_id,
        "league_name": engine.current_state.league_name if engine.current_state else ""
    }


@app.post("/api/settings/week")
@app.post("/api/week")
async def set_week(week: Optional[int] = Body(None, embed=True)):
    """Override or reset the active NFL week."""
    engine.set_week(week)
    await engine.refresh_state()
    return {"status": "ok", "week": engine.week_override or "auto"}


@app.post("/api/settings/display")
@app.post("/api/settings")
async def set_display_settings(
    mode: Optional[str] = Body(None, embed=True),
    speed: Optional[str] = Body(None, embed=True),
    interval: Optional[int] = Body(None, embed=True),
    ticker_speed: Optional[int] = Body(None, embed=True),
    highlights_enabled: Optional[bool] = Body(None, embed=True),
    sound_enabled: Optional[bool] = Body(None, embed=True),
    sound_theme: Optional[str] = Body(None, embed=True),
    injuries_enabled: Optional[bool] = Body(None, embed=True),
    injury_sound_enabled: Optional[bool] = Body(None, embed=True),
    injury_sound_theme: Optional[str] = Body(None, embed=True),
    top_players_only: Optional[bool] = Body(None, embed=True),
    highlight_threshold: Optional[float] = Body(None, embed=True),
    standings_enabled: Optional[bool] = Body(None, embed=True),
    theme: Optional[str] = Body(None, embed=True)
):
    """Set matchup display mode, animation speed, highlight and injury alert parameters."""
    settings = engine.set_display_settings(
        mode=mode,
        speed=speed,
        interval=interval,
        ticker_speed=ticker_speed,
        highlights_enabled=highlights_enabled,
        sound_enabled=sound_enabled,
        sound_theme=sound_theme,
        injuries_enabled=injuries_enabled,
        injury_sound_enabled=injury_sound_enabled,
        injury_sound_theme=injury_sound_theme,
        top_players_only=top_players_only,
        highlight_threshold=highlight_threshold,
        standings_enabled=standings_enabled,
        theme=theme
    )
    if engine.current_state:
        engine.current_state.display_settings = settings
    await ws_manager.broadcast({
        "type": "UPDATE_DISPLAY_SETTINGS",
        "settings": settings.model_dump()
    })
    return {"status": "ok", "settings": settings.model_dump()}


@app.post("/api/settings/theme")
async def set_theme_setting(theme: str = Body(..., embed=True)):
    """Set active visual design theme."""
    settings = engine.set_display_settings(theme=theme)
    if engine.current_state:
        engine.current_state.display_settings = settings
    await ws_manager.broadcast({
        "type": "UPDATE_DISPLAY_SETTINGS",
        "settings": settings.model_dump()
    })
    return {"status": "ok", "theme": settings.theme, "settings": settings.model_dump()}


@app.post("/api/settings/highlights")
async def toggle_highlights(highlights_enabled: Optional[bool] = Body(None, embed=True)):
    """Toggle or set highlight banner alerts enabled state."""
    new_val = (not engine.display_settings.highlights_enabled) if highlights_enabled is None else highlights_enabled
    settings = engine.set_display_settings(highlights_enabled=new_val)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "highlights_enabled": settings.highlights_enabled}


@app.post("/api/settings/injuries")
async def toggle_injuries(injuries_enabled: Optional[bool] = Body(None, embed=True)):
    """Toggle or set live injury alerts enabled state."""
    new_val = (not engine.display_settings.injuries_enabled) if injuries_enabled is None else injuries_enabled
    settings = engine.set_display_settings(injuries_enabled=new_val)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "injuries_enabled": settings.injuries_enabled}


@app.post("/api/settings/injury-sound")
async def toggle_injury_sound(injury_sound_enabled: Optional[bool] = Body(None, embed=True)):
    """Toggle or set injury audio alert sound enabled state."""
    new_val = (not engine.display_settings.injury_sound_enabled) if injury_sound_enabled is None else injury_sound_enabled
    settings = engine.set_display_settings(injury_sound_enabled=new_val)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "injury_sound_enabled": settings.injury_sound_enabled}


@app.post("/api/settings/injury-sound-theme")
async def set_injury_sound_theme(injury_sound_theme: str = Body("whistle_blow", embed=True)):
    """Set injury sound effect theme (whistle_blow, buzzer_flat, flatline, record_scratch)."""
    settings = engine.set_display_settings(injury_sound_theme=injury_sound_theme)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "injury_sound_theme": settings.injury_sound_theme, "settings": settings.model_dump()}


@app.post("/api/settings/sound-theme")
async def set_sound_theme(sound_theme: str = Body("fox_horn", embed=True)):
    """Set highlight sound effect theme (fox_horn, redzone, td_siren, brass_fanfare)."""
    settings = engine.set_display_settings(sound_theme=sound_theme)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "settings": settings.model_dump()}


@app.post("/api/settings/sound")
async def toggle_sound(sound_enabled: Optional[bool] = Body(None, embed=True)):
    """Toggle or set highlight sound enabled state."""
    new_val = (not engine.display_settings.sound_enabled) if sound_enabled is None else sound_enabled
    settings = engine.set_display_settings(sound_enabled=new_val)
    if engine.current_state:
        engine.current_state.display_settings = settings
        await ws_manager.broadcast({
            "type": "UPDATE_DISPLAY_SETTINGS",
            "settings": settings.model_dump()
        })
    return {"status": "ok", "sound_enabled": settings.sound_enabled}


# ==============================================================================
# Sleeper Player Database & NFL Trade Cache Endpoints
# ==============================================================================

@app.get("/api/players/cache-info")
async def get_player_cache_info():
    """Return status, age, and size of the Sleeper player/trade database cache."""
    return engine.sleeper.get_cache_info()


@app.post("/api/players/refresh-cache")
async def refresh_player_cache():
    """Trigger an immediate download of the NFL player database from Sleeper to update trades."""
    logger.info("Admin initiated full NFL player cache refresh...")
    previous = engine.sleeper.players_dict
    count = await engine.sleeper.refresh_players_cache()
    if engine.sleeper.players_dict is previous:  # Kept when the download fails
        raise HTTPException(status_code=502, detail="Sleeper's player list could not be downloaded.")
    engine.espn._load_player_index()
    # Refresh engine state with updated player teams
    await engine.refresh_state()
    info = engine.sleeper.get_cache_info()
    return {"status": "ok", "message": f"Successfully updated {count} NFL players", "cache_info": info}


# ==============================================================================
# Simulation & Testing Endpoints
# ==============================================================================

@app.post("/api/test/mock-league")
async def mock_league(teams_count: int = Body(12, embed=True)):
    """Generate a simulated league with 6, 8, 10, 12, 14, or 16 teams."""
    state = engine.generate_mock_league(teams_count)
    await ws_manager.broadcast({
        "type": "UPDATE_MATCHUPS",
        "state": state.model_dump()
    })
    return {"status": "ok", "teams_count": teams_count, "matchups_count": len(state.matchups)}


@app.post("/api/test/standings")
async def show_test_standings():
    """Show the live standings with made-up results."""
    standings = engine.simulate_standings()
    if not standings["rows"]:
        raise HTTPException(status_code=404, detail="No teams loaded")
    await ws_manager.broadcast({"type": "SHOW_STANDINGS", "standings": standings})
    return {"status": "ok", "standings": standings}


@app.post("/api/test/set-redzone")
async def set_test_redzone(
    matchup_id: int = Body(1, embed=True),
    team_side: str = Body("a", embed=True),
    count: int = Body(1, embed=True),
    player_names: Optional[List[str]] = Body(None, embed=True)
):
    """Dynamically set the Red Zone alert count on a matchup team for live testing."""
    success = engine.set_mock_redzone(matchup_id, team_side, count, player_names)
    if success and engine.current_state:
        await ws_manager.broadcast({
            "type": "UPDATE_MATCHUPS",
            "state": engine.current_state.model_dump()
        })
        return {"status": "ok", "matchup_id": matchup_id, "team_side": team_side, "count": count}
    raise HTTPException(status_code=404, detail="Matchup or team not found")


@app.post("/api/test/set-minutes")
async def set_test_minutes(
    matchup_id: int = Body(1, embed=True),
    team_side: str = Body("a", embed=True),
    minutes: float = Body(270.0, embed=True)
):
    """Dynamically set the minutes played on a matchup team (0 to 540) for live testing."""
    success = engine.set_mock_minutes(matchup_id, team_side, minutes)
    if success and engine.current_state:
        await ws_manager.broadcast({
            "type": "UPDATE_MATCHUPS",
            "state": engine.current_state.model_dump()
        })
        return {"status": "ok", "matchup_id": matchup_id, "team_side": team_side, "minutes": minutes}
    raise HTTPException(status_code=404, detail="Matchup or team not found")


@app.post("/api/test/clear-overrides")
async def clear_test_overrides():
    """Clear all active test/simulation overrides and refresh state."""
    engine.clear_mock_overrides()
    await engine.refresh_state()
    return {"status": "ok", "message": "All test overrides cleared"}


@app.post("/api/test/highlight")
async def trigger_test_highlight(
    player_name: str = Body("Josh Allen", embed=True),
    delta_points: float = Body(6.4, embed=True),
    fantasy_team_name: str = Body("auto", embed=True),
    position: str = Body("QB", embed=True),
    nfl_team: str = Body("BUF", embed=True),
    headshot_url: Optional[str] = Body(None, embed=True),
    highlight_type: Optional[str] = Body(None, embed=True),
    is_touchdown: Optional[bool] = Body(None, embed=True),
    is_starter: Optional[bool] = Body(None, embed=True),
    roster_slot: Optional[str] = Body(None, embed=True)
):
    """Trigger a manual test highlight event with custom parameters."""
    highlight = engine.trigger_test_highlight(
        player_name=player_name,
        delta_points=delta_points,
        fantasy_team_name=fantasy_team_name,
        position=position,
        nfl_team=nfl_team,
        headshot_url=headshot_url,
        highlight_type=highlight_type,
        is_touchdown=is_touchdown,
        is_starter=is_starter,
        roster_slot=roster_slot
    )
    await ws_manager.broadcast({
        "type": "PUSH_HIGHLIGHT",
        "highlight": highlight.model_dump()
    })
    return {"status": "ok", "highlight": highlight.model_dump()}


@app.post("/api/test/injury")
async def trigger_test_injury(
    player_name: str = Body("CeeDee Lamb", embed=True),
    injury_status: str = Body("Out", embed=True),
    injury_detail: str = Body("Shoulder - Out for game", embed=True),
    fantasy_team_name: str = Body("auto", embed=True),
    position: str = Body("WR", embed=True),
    nfl_team: str = Body("DAL", embed=True),
    headshot_url: Optional[str] = Body(None, embed=True),
    points: Optional[float] = Body(None, embed=True),
    is_starter: Optional[bool] = Body(None, embed=True),
    roster_slot: Optional[str] = Body(None, embed=True)
):
    """Trigger a manual test injury alert event with custom parameters."""
    injury = engine.trigger_test_injury(
        player_name=player_name,
        injury_status=injury_status,
        injury_detail=injury_detail,
        fantasy_team_name=fantasy_team_name,
        position=position,
        nfl_team=nfl_team,
        headshot_url=headshot_url,
        points=points,
        is_starter=is_starter,
        roster_slot=roster_slot
    )
    await ws_manager.broadcast({
        "type": "PUSH_INJURY",
        "injury": injury.model_dump()
    })
    return {"status": "ok", "injury": injury.model_dump()}


@app.post("/api/test/simulate-delta")
async def simulate_delta():
    """Simulate a random fantasy scoring play."""
    highlight = engine.simulate_random_delta()
    if highlight:
        await ws_manager.broadcast({
            "type": "PUSH_HIGHLIGHT",
            "highlight": highlight.model_dump()
        })
    return {"status": "ok", "highlight": highlight.model_dump() if highlight else None}


@app.post("/api/test/simulate-injury")
async def simulate_injury():
    """Simulate a random fantasy player injury alert."""
    injury = engine.simulate_random_injury()
    if injury:
        await ws_manager.broadcast({
            "type": "PUSH_INJURY",
            "injury": injury.model_dump()
        })
    return {"status": "ok", "injury": injury.model_dump() if injury else None}


@app.post("/api/test/toggle-simulation")
async def toggle_simulation(enable: Optional[bool] = Body(None, embed=True)):
    """Enable or disable background test play simulation."""
    is_active = engine.toggle_simulation(enable)
    return {"status": "ok", "simulation_active": is_active}


# ==============================================================================
# WebSocket Endpoint
# ==============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Real-time bi-directional event stream to connected HUD overlays."""
    await ws_manager.connect(websocket)
    try:
        # Send initial snapshot immediately upon connect
        if engine.current_state:
            await websocket.send_json({
                "type": "INITIAL_STATE",
                "state": engine.current_state.model_dump()
            })

        while True:
            data = await websocket.receive_json()
            # Handle client-side commands or pings
            msg_type = data.get("type")
            if msg_type == "PING":
                await websocket.send_json({"type": "PONG"})
            elif msg_type == "REQUEST_STATE":
                if engine.current_state:
                    await websocket.send_json({
                        "type": "INITIAL_STATE",
                        "state": engine.current_state.model_dump()
                    })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.warning(f"WebSocket connection encountered error: {e}")
        ws_manager.disconnect(websocket)


# ==============================================================================
# Standalone CLI Entry Point
# ==============================================================================

def exit_with_parent():
    """Stop the server as soon as stdin closes, which happens however the Mac app ends (also on a crash)."""
    while os.read(0, 1024):
        pass
    os.kill(os.getpid(), signal.SIGTERM)


if __name__ == "__main__":
    import uvicorn
    if os.getenv("HUD_EXIT_WITH_PARENT"):
        threading.Thread(target=exit_with_parent, daemon=True).start()
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False, timeout_graceful_shutdown=2)
