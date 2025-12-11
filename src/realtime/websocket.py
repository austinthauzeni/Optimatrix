"""
WebSocket handler for real-time communication
"""
import json
import logging
import asyncio
from typing import Dict, Any, List, Optional
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import handle_exceptions, async_timer_decorator
from shared.constants import CACHE_KEYS

from .models import WebSocketConnection, RealTimeEvent, Notification, DashboardConfig
from .services import RealTimeService, NotificationService

logger = logging.getLogger(__name__)


class OptimaxConsumer(AsyncWebsocketConsumer):
    """
    Main WebSocket consumer for Optimax real-time features
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.connection_id = None
        self.user = None
        self.connection_type = 'public'
        self.subscribed_queues = []
        self.subscribed_agents = []
        self.subscribed_events = []
        self.heartbeat_task = None
        self.connection_record = None
    
    async def connect(self):
        """
        Handle WebSocket connection
        """
        try:
            # Get user from scope
            self.user = self.scope.get('user', AnonymousUser())
            
            # Generate connection ID
            self.connection_id = OptimaxUtils.generate_unique_id('ws_')
            
            # Determine connection type
            await self._determine_connection_type()
            
            # Accept connection
            await self.accept()
            
            # Create connection record
            await self._create_connection_record()
            
            # Start heartbeat
            self.heartbeat_task = asyncio.create_task(self._start_heartbeat())
            
            # Send connection established message
            await self._send_connection_established()
            
            logger.info(f"WebSocket connected: {self.connection_id} - User: {self.user} - Type: {self.connection_type}")
            
        except Exception as e:
            logger.error(f"WebSocket connection error: {e}")
            await self.close(code=4001)
    
    async def disconnect(self, close_code):
        """
        Handle WebSocket disconnection
        """
        try:
            # Stop heartbeat
            if self.heartbeat_task:
                self.heartbeat_task.cancel()
            
            # Update connection record
            if self.connection_record:
                await self._mark_connection_disconnected()
            
            # Remove from connection manager
            await RealTimeService.remove_connection(self.connection_id)
            
            logger.info(f"WebSocket disconnected: {self.connection_id} - Code: {close_code}")
            
        except Exception as e:
            logger.error(f"WebSocket disconnection error: {e}")
    
    async def receive(self, text_data):
        """
        Handle incoming WebSocket messages
        """
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            message_data = data.get('data', {})
            
            # Update connection activity
            await self._update_connection_activity()
            
            # Route message to appropriate handler
            await self._handle_message(message_type, message_data)
            
        except json.JSONDecodeError:
            await self._send_error('Invalid JSON format')
        except Exception as e:
            logger.error(f"WebSocket receive error: {e}")
            await self._send_error('Internal server error')
    
    async def _handle_message(self, message_type: str, data: Dict[str, Any]):
        """
        Route messages to appropriate handlers
        """
        message_handlers = {
            'subscribe': self._handle_subscribe,
            'unsubscribe': self._handle_unsubscribe,
            'heartbeat': self._handle_heartbeat,
            'get_dashboard_data': self._handle_get_dashboard_data,
            'get_notifications': self._handle_get_notifications,
            'mark_notification_read': self._handle_mark_notification_read,
            'update_dashboard_config': self._handle_update_dashboard_config,
            'custom_event': self._handle_custom_event,
        }
        
        handler = message_handlers.get(message_type)
        if handler:
            await handler(data)
        else:
            await self._send_error(f'Unknown message type: {message_type}')
    
    async def _handle_subscribe(self, data: Dict[str, Any]):
        """
        Handle subscription requests
        """
        try:
            queues = data.get('queues', [])
            agents = data.get('agents', [])
            events = data.get('events', [])
            
            # Validate subscriptions
            valid_queues = await self._validate_queues(queues)
            valid_agents = await self._validate_agents(agents)
            valid_events = await self._validate_events(events)
            
            # Update subscriptions
            self.subscribed_queues = valid_queues
            self.subscribed_agents = valid_agents
            self.subscribed_events = valid_events
            
            # Update connection record
            await self._update_subscriptions()
            
            # Add to connection manager
            await RealTimeService.add_connection(
                self.connection_id,
                self.user,
                self.connection_type,
                self.subscribed_queues,
                self.subscribed_agents,
                self.subscribed_events
            )
            
            # Send subscription confirmation
            await self._send_message('subscription_confirmed', {
                'queues': self.subscribed_queues,
                'agents': self.subscribed_agents,
                'events': self.subscribed_events
            })
            
            logger.info(f"Subscriptions updated for {self.connection_id}: queues={self.subscribed_queues}, agents={self.subscribed_agents}, events={self.subscribed_events}")
            
        except Exception as e:
            logger.error(f"Subscription error: {e}")
            await self._send_error('Failed to process subscription')
    
    async def _handle_unsubscribe(self, data: Dict[str, Any]):
        """
        Handle unsubscribe requests
        """
        try:
            queues = data.get('queues', [])
            agents = data.get('agents', [])
            events = data.get('events', [])
            
            # Remove specified subscriptions
            if queues:
                self.subscribed_queues = [q for q in self.subscribed_queues if q not in queues]
            if agents:
                self.subscribed_agents = [a for a in self.subscribed_agents if a not in agents]
            if events:
                self.subscribed_events = [e for e in self.subscribed_events if e not in events]
            
            # Update connection record
            await self._update_subscriptions()
            
            # Update connection manager
            await RealTimeService.update_connection_subscriptions(
                self.connection_id,
                self.subscribed_queues,
                self.subscribed_agents,
                self.subscribed_events
            )
            
            await self._send_message('unsubscription_confirmed', {
                'queues': queues,
                'agents': agents,
                'events': events
            })
            
        except Exception as e:
            logger.error(f"Unsubscribe error: {e}")
            await self._send_error('Failed to process unsubscribe')
    
    async def _handle_heartbeat(self, data: Dict[str, Any]):
        """
        Handle heartbeat messages
        """
        try:
            # Update heartbeat timestamp
            await self._update_heartbeat()
            
            # Respond to heartbeat
            await self._send_message('heartbeat_ack', {
                'timestamp': timezone.now().isoformat()
            })
            
        except Exception as e:
            logger.error(f"Heartbeat error: {e}")
    
    async def _handle_get_dashboard_data(self, data: Dict[str, Any]):
        """
        Handle dashboard data requests
        """
        try:
            dashboard_type = data.get('dashboard_type', 'overview')
            refresh = data.get('refresh', False)
            
            # Get dashboard data
            dashboard_data = await RealTimeService.get_dashboard_data(
                self.user,
                dashboard_type,
                self.subscribed_queues,
                self.subscribed_agents,
                refresh
            )
            
            await self._send_message('dashboard_data', dashboard_data)
            
        except Exception as e:
            logger.error(f"Dashboard data error: {e}")
            await self._send_error('Failed to get dashboard data')
    
    async def _handle_get_notifications(self, data: Dict[str, Any]):
        """
        Handle notification requests
        """
        try:
            unread_only = data.get('unread_only', True)
            limit = data.get('limit', 50)
            
            # Get notifications
            notifications = await NotificationService.get_user_notifications(
                self.user,
                unread_only=unread_only,
                limit=limit
            )
            
            await self._send_message('notifications', {
                'notifications': notifications,
                'unread_count': len([n for n in notifications if n.get('status') in ['pending', 'delivered']])
            })
            
        except Exception as e:
            logger.error(f"Notifications error: {e}")
            await self._send_error('Failed to get notifications')
    
    async def _handle_mark_notification_read(self, data: Dict[str, Any]):
        """
        Handle mark notification as read
        """
        try:
            notification_id = data.get('notification_id')
            
            if notification_id:
                success = await NotificationService.mark_notification_read(
                    self.user,
                    notification_id
                )
                
                if success:
                    await self._send_message('notification_marked_read', {
                        'notification_id': notification_id
                    })
                else:
                    await self._send_error('Failed to mark notification as read')
            else:
                await self._send_error('Notification ID is required')
                
        except Exception as e:
            logger.error(f"Mark notification read error: {e}")
            await self._send_error('Failed to mark notification as read')
    
    async def _handle_update_dashboard_config(self, data: Dict[str, Any]):
        """
        Handle dashboard configuration updates
        """
        try:
            config_data = data.get('config', {})
            
            success = await RealTimeService.update_dashboard_config(
                self.user,
                config_data
            )
            
            if success:
                await self._send_message('dashboard_config_updated', {
                    'config': config_data
                })
            else:
                await self._send_error('Failed to update dashboard configuration')
                
        except Exception as e:
            logger.error(f"Dashboard config update error: {e}")
            await self._send_error('Failed to update dashboard configuration')
    
    async def _handle_custom_event(self, data: Dict[str, Any]):
        """
        Handle custom events from client
        """
        try:
            event_type = data.get('event_type')
            event_data = data.get('event_data', {})
            
            # Log custom event
            logger.debug(f"Custom event from {self.connection_id}: {event_type} - {event_data}")
            
            # Process custom event based on type
            await self._process_custom_event(event_type, event_data)
            
        except Exception as e:
            logger.error(f"Custom event error: {e}")
    
    async def _process_custom_event(self, event_type: str, event_data: Dict[str, Any]):
        """
        Process custom events
        """
        try:
            if event_type == 'agent_status_change':
                # Handle agent status change
                await self._handle_agent_status_change(event_data)
            elif event_type == 'call_action':
                # Handle call actions (mute, hold, transfer, etc.)
                await self._handle_call_action(event_data)
            elif event_type == 'chat_message':
                # Handle chat messages
                await self._handle_chat_message(event_data)
            else:
                logger.debug(f"Unhandled custom event type: {event_type}")
                
        except Exception as e:
            logger.error(f"Custom event processing error: {e}")
    
    async def _handle_agent_status_change(self, data: Dict[str, Any]):
        """
        Handle agent status change requests
        """
        try:
            # This would typically interact with the AMI client
            # For now, just acknowledge the request
            await self._send_message('agent_status_change_ack', {
                'status': 'received',
                'timestamp': timezone.now().isoformat()
            })
            
        except Exception as e:
            logger.error(f"Agent status change error: {e}")
    
    async def _handle_call_action(self, data: Dict[str, Any]):
        """
        Handle call action requests
        """
        try:
            action = data.get('action')
            call_id = data.get('call_id')
            
            # This would typically interact with the AMI client
            # For now, just acknowledge the request
            await self._send_message('call_action_ack', {
                'action': action,
                'call_id': call_id,
                'status': 'received',
                'timestamp': timezone.now().isoformat()
            })
            
        except Exception as e:
            logger.error(f"Call action error: {e}")
    
    async def _handle_chat_message(self, data: Dict[str, Any]):
        """
        Handle chat messages
        """
        try:
            message = data.get('message')
            recipient = data.get('recipient')  # queue, agent, or group
            
            # Broadcast chat message to relevant connections
            await RealTimeService.broadcast_chat_message(
                self.user,
                message,
                recipient,
                self.connection_id
            )
            
        except Exception as e:
            logger.error(f"Chat message error: {e}")
    
    # Utility methods
    
    async def _determine_connection_type(self):
        """Determine connection type based on user permissions"""
        try:
            if self.user.is_anonymous:
                self.connection_type = 'public'
            elif self.user.is_superuser:
                self.connection_type = 'administrator'
            elif await self._user_has_permission('supervisor'):
                self.connection_type = 'supervisor'
            else:
                self.connection_type = 'agent'
                
        except Exception as e:
            logger.error(f"Error determining connection type: {e}")
            self.connection_type = 'public'
    
    @database_sync_to_async
    def _user_has_permission(self, permission: str) -> bool:
        """Check if user has specific permission"""
        try:
            if self.user.is_anonymous:
                return False
            
            # Simplified permission check - in production, use proper permission system
            if permission == 'supervisor':
                return hasattr(self.user, 'profile') and getattr(self.user.profile, 'is_supervisor', False)
            elif permission == 'administrator':
                return self.user.is_staff or self.user.is_superuser
            
            return False
            
        except Exception:
            return False
    
    async def _create_connection_record(self):
        """Create WebSocket connection record in database"""
        try:
            user_agent = self.scope.get('headers', {}).get(b'user-agent', b'').decode('utf-8')
            ip_address = self._get_client_ip()
            
            self.connection_record = await WebSocketConnection.objects.acreate(
                connection_id=self.connection_id,
                user=self.user if not self.user.is_anonymous else None,
                session_key=self.scope.get('session', {}).get('session_key'),
                connection_type=self.connection_type,
                user_agent=user_agent,
                ip_address=ip_address,
                connect_time=timezone.now(),
                last_heartbeat=timezone.now()
            )
            
        except Exception as e:
            logger.error(f"Error creating connection record: {e}")
    
    async def _update_connection_activity(self):
        """Update connection activity timestamp"""
        try:
            if self.connection_record:
                self.connection_record.last_activity = timezone.now()
                await self.connection_record.asave()
        except Exception as e:
            logger.debug(f"Error updating connection activity: {e}")
    
    async def _update_heartbeat(self):
        """Update heartbeat timestamp"""
        try:
            if self.connection_record:
                self.connection_record.last_heartbeat = timezone.now()
                await self.connection_record.asave()
        except Exception as e:
            logger.debug(f"Error updating heartbeat: {e}")
    
    async def _update_subscriptions(self):
        """Update connection subscriptions"""
        try:
            if self.connection_record:
                self.connection_record.subscribed_queues = self.subscribed_queues
                self.connection_record.subscribed_agents = self.subscribed_agents
                self.connection_record.subscribed_events = self.subscribed_events
                await self.connection_record.asave()
        except Exception as e:
            logger.error(f"Error updating subscriptions: {e}")
    
    async def _mark_connection_disconnected(self):
        """Mark connection as disconnected"""
        try:
            if self.connection_record:
                self.connection_record.mark_disconnected()
        except Exception as e:
            logger.error(f"Error marking connection disconnected: {e}")
    
    async def _validate_queues(self, queues: List[str]) -> List[str]:
        """Validate queue subscriptions"""
        try:
            # In production, validate against actual queues in the system
            from queue_processor.models import Queue
            valid_queues = []
            
            for queue_name in queues:
                try:
                    queue = await Queue.objects.aget(name=queue_name)
                    valid_queues.append(queue_name)
                except Queue.DoesNotExist:
                    logger.warning(f"Invalid queue subscription: {queue_name}")
            
            return valid_queues
            
        except Exception as e:
            logger.error(f"Error validating queues: {e}")
            return []
    
    async def _validate_agents(self, agents: List[str]) -> List[str]:
        """Validate agent subscriptions"""
        try:
            # In production, validate against actual agents in the system
            from queue_processor.models import Agent
            valid_agents = []
            
            for agent_id in agents:
                try:
                    agent = await Agent.objects.aget(agent_id=agent_id)
                    valid_agents.append(agent_id)
                except Agent.DoesNotExist:
                    logger.warning(f"Invalid agent subscription: {agent_id}")
            
            return valid_agents
            
        except Exception as e:
            logger.error(f"Error validating agents: {e}")
            return []
    
    async def _validate_events(self, events: List[str]) -> List[str]:
        """Validate event subscriptions"""
        try:
            valid_events = []
            allowed_events = [
                'queue_update', 'agent_status', 'call_start', 'call_end',
                'call_transfer', 'recording_ready', 'system_alert',
                'notification', 'statistics_update'
            ]
            
            for event in events:
                if event in allowed_events:
                    valid_events.append(event)
                else:
                    logger.warning(f"Invalid event subscription: {event}")
            
            return valid_events
            
        except Exception as e:
            logger.error(f"Error validating events: {e}")
            return []
    
    def _get_client_ip(self) -> str:
        """Get client IP address"""
        try:
            x_forwarded_for = self.scope.get('headers', {}).get(b'x-forwarded-for', b'').decode('utf-8')
            if x_forwarded_for:
                return x_forwarded_for.split(',')[0].strip()
            
            return self.scope.get('client', [''])[0]
        except Exception:
            return ''
    
    async def _start_heartbeat(self):
        """Start heartbeat monitoring"""
        try:
            while True:
                await asyncio.sleep(30)  # Check every 30 seconds
                
                # Check if heartbeat is recent
                if self.connection_record and self.connection_record.last_heartbeat:
                    time_since_heartbeat = (timezone.now() - self.connection_record.last_heartbeat).total_seconds()
                    
                    if time_since_heartbeat > 60:  # 60 seconds without heartbeat
                        logger.warning(f"Connection {self.connection_id} heartbeat timeout")
                        await self.close(code=4002)
                        break
                        
        except asyncio.CancelledError:
            # Heartbeat task was cancelled
            pass
        except Exception as e:
            logger.error(f"Heartbeat monitoring error: {e}")
    
    async def _send_connection_established(self):
        """Send connection established message"""
        await self._send_message('connection_established', {
            'connection_id': self.connection_id,
            'user': self.user.username if self.user and not self.user.is_anonymous else 'anonymous',
            'connection_type': self.connection_type,
            'timestamp': timezone.now().isoformat(),
            'server_version': '1.0.0'
        })
    
    async def _send_message(self, message_type: str, data: Dict[str, Any]):
        """Send message to client"""
        try:
            message = {
                'type': message_type,
                'data': data,
                'timestamp': timezone.now().isoformat()
            }
            
            await self.send(text_data=json.dumps(message))
            
            # Update message count
            if self.connection_record:
                self.connection_record.message_count_sent += 1
                self.connection_record.total_data_sent += len(json.dumps(message))
                await self.connection_record.asave()
                
        except Exception as e:
            logger.error(f"Error sending message: {e}")
    
    async def _send_error(self, error_message: str):
        """Send error message to client"""
        await self._send_message('error', {
            'message': error_message,
            'code': 'client_error'
        })
    
    # Methods for sending events to client
    
    async def send_queue_update(self, event):
        """Send queue update to client"""
        if 'queue_update' in self.subscribed_events:
            await self._send_message('queue_update', event)
    
    async def send_agent_status(self, event):
        """Send agent status update to client"""
        if 'agent_status' in self.subscribed_events:
            await self._send_message('agent_status', event)
    
    async def send_call_event(self, event):
        """Send call event to client"""
        event_type = event.get('event_type')
        if event_type in self.subscribed_events:
            await self._send_message(event_type, event)
    
    async def send_system_alert(self, event):
        """Send system alert to client"""
        if 'system_alert' in self.subscribed_events:
            await self._send_message('system_alert', event)
    
    async def send_notification(self, event):
        """Send notification to client"""
        if 'notification' in self.subscribed_events:
            await self._send_message('notification', event)
    
    async def send_statistics_update(self, event):
        """Send statistics update to client"""
        if 'statistics_update' in self.subscribed_events:
            await self._send_message('statistics_update', event)


class AgentConsumer(OptimaxConsumer):
    """
    WebSocket consumer specifically for agents
    """
    
    async def _determine_connection_type(self):
        """Agent connections always have type 'agent'"""
        self.connection_type = 'agent'
    
    async def _validate_queues(self, queues: List[str]) -> List[str]:
        """Agents can only subscribe to their own queues"""
        try:
            if not self.user or self.user.is_anonymous:
                return []
            
            # Get agent's queues
            from queue_processor.models import Agent
            try:
                agent = await Agent.objects.aget(user=self.user)
                agent_queues = [agent.current_queue.name] if agent.current_queue else []
                
                # Filter requested queues to only include agent's queues
                valid_queues = [q for q in queues if q in agent_queues]
                return valid_queues
                
            except Agent.DoesNotExist:
                return []
                
        except Exception as e:
            logger.error(f"Error validating agent queues: {e}")
            return []
    
    async def _validate_agents(self, agents: List[str]) -> List[str]:
        """Agents can only subscribe to themselves"""
        try:
            if not self.user or self.user.is_anonymous:
                return []
            
            # Get agent ID
            from queue_processor.models import Agent
            try:
                agent = await Agent.objects.aget(user=self.user)
                agent_id = agent.agent_id
                
                # Filter requested agents to only include themselves
                valid_agents = [a for a in agents if a == agent_id]
                return valid_agents
                
            except Agent.DoesNotExist:
                return []
                
        except Exception as e:
            logger.error(f"Error validating agent subscriptions: {e}")
            return []


class SupervisorConsumer(OptimaxConsumer):
    """
    WebSocket consumer specifically for supervisors
    """
    
    async def _determine_connection_type(self):
        """Supervisor connections always have type 'supervisor'"""
        self.connection_type = 'supervisor'
    
    async def _validate_queues(self, queues: List[str]) -> List[str]:
        """Supervisors can subscribe to any queues they manage"""
        try:
            # In production, check which queues the supervisor manages
            # For now, allow all queues
            from queue_processor.models import Queue
            valid_queues = []
            
            for queue_name in queues:
                try:
                    await Queue.objects.aget(name=queue_name)
                    valid_queues.append(queue_name)
                except Queue.DoesNotExist:
                    logger.warning(f"Invalid queue subscription: {queue_name}")
            
            return valid_queues
            
        except Exception as e:
            logger.error(f"Error validating supervisor queues: {e}")
            return []
    
    async def _validate_agents(self, agents: List[str]) -> List[str]:
        """Supervisors can subscribe to any agents in their teams"""
        try:
            # In production, check which agents are in supervisor's teams
            # For now, allow all agents
            from queue_processor.models import Agent
            valid_agents = []
            
            for agent_id in agents:
                try:
                    await Agent.objects.aget(agent_id=agent_id)
                    valid_agents.append(agent_id)
                except Agent.DoesNotExist:
                    logger.warning(f"Invalid agent subscription: {agent_id}")
            
            return valid_agents
            
        except Exception as e:
            logger.error(f"Error validating supervisor agents: {e}")
            return []