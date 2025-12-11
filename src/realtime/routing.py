"""
URL routing for WebSocket connections
"""
from django.urls import re_path
from . import websocket

websocket_urlpatterns = [
    # Main WebSocket endpoints
    re_path(r'ws/realtime/$', websocket.OptimaxConsumer.as_asgi()),
    re_path(r'ws/agent/$', websocket.AgentConsumer.as_asgi()),
    re_path(r'ws/supervisor/$', websocket.SupervisorConsumer.as_asgi()),
    re_path(r'ws/chat/$', websocket.ChatConsumer.as_asgi()),
    
    # Specific WebSocket endpoints with parameters
    re_path(r'ws/queue/(?P<queue_name>\w+)/$', websocket.OptimaxConsumer.as_asgi()),
    re_path(r'ws/agent/(?P<agent_id>\w+)/$', websocket.AgentConsumer.as_asgi()),
]