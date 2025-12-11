"""
Channel layer management for real-time communication
"""
import logging
import asyncio
from typing import Dict, Any, List, Optional
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.utils import timezone

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import handle_exceptions

logger = logging.getLogger(__name__)


class ChannelManager:
    """
    Manages channel layer operations for real-time communication
    """
    
    def __init__(self):
        self.channel_layer = get_channel_layer()
        self.connection_groups = {}  # Track connection groups
    
    @handle_exceptions(default_response=False)
    async def add_connection_to_group(self, connection_id: str, group_name: str) -> bool:
        """
        Add connection to channel group
        """
        try:
            await self.channel_layer.group_add(group_name, connection_id)
            
            # Track group membership
            if connection_id not in self.connection_groups:
                self.connection_groups[connection_id] = set()
            self.connection_groups[connection_id].add(group_name)
            
            logger.debug(f"Added connection {connection_id} to group {group_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding connection to group: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def remove_connection_from_group(self, connection_id: str, group_name: str) -> bool:
        """
        Remove connection from channel group
        """
        try:
            await self.channel_layer.group_discard(group_name, connection_id)
            
            # Update group tracking
            if connection_id in self.connection_groups:
                self.connection_groups[connection_id].discard(group_name)
                if not self.connection_groups[connection_id]:
                    del self.connection_groups[connection_id]
            
            logger.debug(f"Removed connection {connection_id} from group {group_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error removing connection from group: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def remove_connection_from_all_groups(self, connection_id: str) -> bool:
        """
        Remove connection from all groups
        """
        try:
            if connection_id in self.connection_groups:
                groups = self.connection_groups[connection_id].copy()
                
                for group_name in groups:
                    await self.remove_connection_from_group(connection_id, group_name)
            
            logger.debug(f"Removed connection {connection_id} from all groups")
            return True
            
        except Exception as e:
            logger.error(f"Error removing connection from all groups: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def send_to_group(self, group_name: str, message: Dict[str, Any]) -> bool:
        """
        Send message to channel group
        """
        try:
            await self.channel_layer.group_send(group_name, message)
            logger.debug(f"Sent message to group {group_name}: {message.get('type')}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending message to group: {e}")
            return False
    
    @handle_exceptions(default_response=False)
    async def send_to_connection(self, connection_id: str, message: Dict[str, Any]) -> bool:
        """
        Send message directly to connection
        """
        try:
            await self.channel_layer.send(connection_id, message)
            logger.debug(f"Sent message to connection {connection_id}: {message.get('type')}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending message to connection: {e}")
            return False
    
    @handle_exceptions(default_response=[])
    async def get_group_connections(self, group_name: str) -> List[str]:
        """
        Get list of connection IDs in a group
        """
        try:
            # Note: This is a simplified implementation
            # In production, you might need to track this separately
            connections = []
            
            for conn_id, groups in self.connection_groups.items():
                if group_name in groups:
                    connections.append(conn_id)
            
            return connections
            
        except Exception as e:
            logger.error(f"Error getting group connections: {e}")
            return []
    
    @handle_exceptions(default_response=0)
    async def get_group_size(self, group_name: str) -> int:
        """
        Get number of connections in group
        """
        try:
            connections = await self.get_group_connections(group_name)
            return len(connections)
            
        except Exception as e:
            logger.error(f"Error getting group size: {e}")
            return 0


class GroupManager:
    """
    Manages channel groups for different entity types
    """
    
    def __init__(self):
        self.channel_manager = ChannelManager()
    
    @handle_exceptions(default_response=False)
    async def subscribe_to_queue(self, connection_id: str, queue_name: str) -> bool:
        """
        Subscribe connection to queue updates
        """
        group_name = f"queue_{queue_name}"
        return await self.channel_manager.add_connection_to_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def unsubscribe_from_queue(self, connection_id: str, queue_name: str) -> bool:
        """
        Unsubscribe connection from queue updates
        """
        group_name = f"queue_{queue_name}"
        return await self.channel_manager.remove_connection_from_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def subscribe_to_agent(self, connection_id: str, agent_id: str) -> bool:
        """
        Subscribe connection to agent updates
        """
        group_name = f"agent_{agent_id}"
        return await self.channel_manager.add_connection_to_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def unsubscribe_from_agent(self, connection_id: str, agent_id: str) -> bool:
        """
        Unsubscribe connection from agent updates
        """
        group_name = f"agent_{agent_id}"
        return await self.channel_manager.remove_connection_from_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def subscribe_to_user(self, connection_id: str, user_id: str) -> bool:
        """
        Subscribe connection to user-specific updates
        """
        group_name = f"user_{user_id}"
        return await self.channel_manager.add_connection_to_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def unsubscribe_from_user(self, connection_id: str, user_id: str) -> bool:
        """
        Unsubscribe connection from user-specific updates
        """
        group_name = f"user_{user_id}"
        return await self.channel_manager.remove_connection_from_group(connection_id, group_name)
    
    @handle_exceptions(default_response=False)
    async def subscribe_to_broadcast_group(self, connection_id: str, group_name: str) -> bool:
        """
        Subscribe connection to broadcast group
        """
        full_group_name = f"broadcast_{group_name}"
        return await self.channel_manager.add_connection_to_group(connection_id, full_group_name)
    
    @handle_exceptions(default_response=False)
    async def unsubscribe_from_broadcast_group(self, connection_id: str, group_name: str) -> bool:
        """
        Unsubscribe connection from broadcast group
        """
        full_group_name = f"broadcast_{group_name}"
        return await self.channel_manager.remove_connection_from_group(connection_id, full_group_name)
    
    @handle_exceptions(default_response=False)
    async def send_queue_update(self, queue_name: str, update_data: Dict[str, Any]) -> bool:
        """
        Send queue update to all subscribers
        """
        group_name = f"queue_{queue_name}"
        message = {
            'type': 'queue_update',
            'data': update_data
        }
        return await self.channel_manager.send_to_group(group_name, message)
    
    @handle_exceptions(default_response=False)
    async def send_agent_update(self, agent_id: str, update_data: Dict[str, Any]) -> bool:
        """
        Send agent update to all subscribers
        """
        group_name = f"agent_{agent_id}"
        message = {
            'type': 'agent_status',
            'data': update_data
        }
        return await self.channel_manager.send_to_group(group_name, message)
    
    @handle_exceptions(default_response=False)
    async def send_user_notification(self, user_id: str, notification_data: Dict[str, Any]) -> bool:
        """
        Send notification to specific user
        """
        group_name = f"user_{user_id}"
        message = {
            'type': 'notification',
            'data': notification_data
        }
        return await self.channel_manager.send_to_group(group_name, message)
    
    @handle_exceptions(default_response=False)
    async def send_broadcast_message(self, group_name: str, message_data: Dict[str, Any]) -> bool:
        """
        Send message to broadcast group
        """
        full_group_name = f"broadcast_{group_name}"
        message = {
            'type': 'broadcast_message',
            'data': message_data
        }
        return await self.channel_manager.send_to_group(full_group_name, message)
    
    @handle_exceptions(default_response=False)
    async def send_system_alert(self, alert_data: Dict[str, Any]) -> bool:
        """
        Send system alert to all connected clients
        """
        message = {
            'type': 'system_alert',
            'data': alert_data
        }
        return await self.channel_manager.send_to_group('system_alerts', message)


class EventBroadcaster:
    """
    Handles broadcasting of real-time events
    """
    
    def __init__(self):
        self.group_manager = GroupManager()
        self.channel_manager = ChannelManager()
    
    @handle_exceptions
    async def broadcast_queue_event(self, queue_name: str, event_type: str, event_data: Dict[str, Any]):
        """
        Broadcast queue-related event
        """
        with PerformanceTimer(f"Broadcast queue event: {event_type}"):
            update_data = {
                'queue': queue_name,
                'event_type': event_type,
                'data': event_data,
                'timestamp': timezone.now().isoformat()
            }
            
            await self.group_manager.send_queue_update(queue_name, update_data)
            
            # Also broadcast to system monitoring
            await self.group_manager.send_broadcast_message('system_monitoring', {
                'event_type': 'queue_event',
                'queue': queue_name,
                'event_data': event_data
            })
    
    @handle_exceptions
    async def broadcast_agent_event(self, agent_id: str, event_type: str, event_data: Dict[str, Any]):
        """
        Broadcast agent-related event
        """
        with PerformanceTimer(f"Broadcast agent event: {event_type}"):
            update_data = {
                'agent_id': agent_id,
                'event_type': event_type,
                'data': event_data,
                'timestamp': timezone.now().isoformat()
            }
            
            await self.group_manager.send_agent_update(agent_id, update_data)
            
            # Also notify user if agent has associated user
            from queue_processor.models import Agent
            try:
                agent = await Agent.objects.aget(agent_id=agent_id)
                if agent.user:
                    await self.group_manager.send_user_notification(
                        str(agent.user.id),
                        {
                            'type': 'agent_status_update',
                            'agent_id': agent_id,
                            'status': event_data.get('status'),
                            'timestamp': timezone.now().isoformat()
                        }
                    )
            except Exception as e:
                logger.debug(f"Error sending agent user notification: {e}")
    
    @handle_exceptions
    async def broadcast_call_event(self, call_data: Dict[str, Any]):
        """
        Broadcast call-related event
        """
        with PerformanceTimer(f"Broadcast call event: {call_data.get('event_type')}"):
            event_type = call_data.get('event_type')
            queue_name = call_data.get('queue')
            agent_id = call_data.get('agent')
            
            # Broadcast to queue subscribers
            if queue_name:
                await self.group_manager.send_queue_update(queue_name, {
                    'event_type': event_type,
                    'call_data': call_data,
                    'timestamp': timezone.now().isoformat()
                })
            
            # Broadcast to agent subscribers
            if agent_id:
                await self.group_manager.send_agent_update(agent_id, {
                    'event_type': event_type,
                    'call_data': call_data,
                    'timestamp': timezone.now().isoformat()
                })
            
            # Broadcast to system monitoring
            await self.group_manager.send_broadcast_message('system_monitoring', {
                'event_type': 'call_event',
                'call_data': call_data
            })
    
    @handle_exceptions
    async def broadcast_system_event(self, event_type: str, event_data: Dict[str, Any], 
                                   priority: str = 'normal'):
        """
        Broadcast system-wide event
        """
        with PerformanceTimer(f"Broadcast system event: {event_type}"):
            alert_data = {
                'event_type': event_type,
                'priority': priority,
                'data': event_data,
                'timestamp': timezone.now().isoformat()
            }
            
            await self.group_manager.send_system_alert(alert_data)
            
            # Log system event
            logger.info(f"System event broadcast: {event_type} - Priority: {priority}")
    
    @handle_exceptions
    async def broadcast_notification(self, user_id: str, notification_data: Dict[str, Any]):
        """
        Broadcast notification to specific user
        """
        with PerformanceTimer(f"Broadcast notification to user {user_id}"):
            await self.group_manager.send_user_notification(user_id, notification_data)
    
    @handle_exceptions
    async def broadcast_to_group(self, group_name: str, message_type: str, 
                               message_data: Dict[str, Any]):
        """
        Broadcast message to custom group
        """
        with PerformanceTimer(f"Broadcast to group {group_name}: {message_type}"):
            message = {
                'type': message_type,
                'data': message_data,
                'timestamp': timezone.now().isoformat()
            }
            
            await self.group_manager.send_broadcast_message(group_name, message)


# Global instances
channel_manager = ChannelManager()
group_manager = GroupManager()
event_broadcaster = EventBroadcaster()