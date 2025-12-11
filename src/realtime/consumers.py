"""
Consumers for handling real-time events from other parts of the system
"""
import logging
import asyncio
from typing import Dict, Any
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.consumer import AsyncConsumer

from shared.utils import PerformanceTimer
from shared.decorators import handle_exceptions

from .channels import event_broadcaster
from .services import RealTimeService, NotificationService

logger = logging.getLogger(__name__)


class QueueEventConsumer(AsyncConsumer):
    """
    Consumes queue events from queue processor
    """
    
    @handle_exceptions
    async def queue_event(self, message):
        """
        Handle queue event from queue processor
        """
        with PerformanceTimer("Process queue event"):
            event_type = message.get('event_type')
            queue_name = message.get('queue')
            event_data = message.get('data', {})
            
            # Broadcast to queue subscribers
            await event_broadcaster.broadcast_queue_event(queue_name, event_type, event_data)
            
            # Update real-time statistics
            await RealTimeService.update_queue_statistics(queue_name, event_data)
            
            # Create system notification for important events
            if event_type in ['queue_paused', 'queue_full', 'service_level_breach']:
                await self._create_queue_notification(queue_name, event_type, event_data)


class AgentEventConsumer(AsyncConsumer):
    """
    Consumes agent events from queue processor and AMI
    """
    
    @handle_exceptions
    async def agent_event(self, message):
        """
        Handle agent event
        """
        with PerformanceTimer("Process agent event"):
            event_type = message.get('event_type')
            agent_id = message.get('agent_id')
            event_data = message.get('data', {})
            
            # Broadcast to agent subscribers
            await event_broadcaster.broadcast_agent_event(agent_id, event_type, event_data)
            
            # Update real-time statistics
            await RealTimeService.update_agent_statistics(agent_id, event_data)
            
            # Create notification for status changes
            if event_type == 'agent_status_change':
                await self._create_agent_status_notification(agent_id, event_data)


class CallEventConsumer(AsyncConsumer):
    """
    Consumes call events from queue processor and AMI
    """
    
    @handle_exceptions
    async def call_event(self, message):
        """
        Handle call event
        """
        with PerformanceTimer("Process call event"):
            event_type = message.get('event_type')
            call_data = message.get('call_data', {})
            
            # Broadcast call event
            await event_broadcaster.broadcast_call_event(call_data)
            
            # Update real-time statistics
            await RealTimeService.update_call_statistics(call_data)
            
            # Create notifications for important call events
            if event_type in ['call_abandoned', 'call_missed', 'long_wait_time']:
                await self._create_call_notification(event_type, call_data)


class RecordingEventConsumer(AsyncConsumer):
    """
    Consumes recording events from recordings module
    """
    
    @handle_exceptions
    async def recording_event(self, message):
        """
        Handle recording event
        """
        with PerformanceTimer("Process recording event"):
            event_type = message.get('event_type')
            recording_data = message.get('recording_data', {})
            
            # Broadcast recording event
            call_data = {
                'event_type': 'recording_ready',
                'call_id': recording_data.get('call_id'),
                'queue': recording_data.get('queue'),
                'agent': recording_data.get('agent'),
                'recording_data': recording_data
            }
            
            await event_broadcaster.broadcast_call_event(call_data)
            
            # Create notification for recording ready
            if event_type == 'recording_ready':
                await self._create_recording_notification(recording_data)


class SystemEventConsumer(AsyncConsumer):
    """
    Consumes system events from various modules
    """
    
    @handle_exceptions
    async def system_event(self, message):
        """
        Handle system event
        """
        with PerformanceTimer("Process system event"):
            event_type = message.get('event_type')
            event_data = message.get('event_data', {})
            priority = message.get('priority', 'normal')
            
            # Broadcast system event
            await event_broadcaster.broadcast_system_event(event_type, event_data, priority)
            
            # Create system notification
            await self._create_system_notification(event_type, event_data, priority)


class NotificationConsumer(AsyncConsumer):
    """
    Handles notification-related events
    """
    
    @handle_exceptions
    async def send_notification(self, message):
        """
        Send notification to users
        """
        with PerformanceTimer("Send notification"):
            notification_type = message.get('notification_type')
            target_users = message.get('target_users', [])
            target_queues = message.get('target_queues', [])
            target_agents = message.get('target_agents', [])
            notification_data = message.get('notification_data', {})
            
            # Create and send notifications
            await NotificationService.create_and_send_notifications(
                notification_type,
                target_users,
                target_queues,
                target_agents,
                notification_data
            )


class ChatConsumer(AsyncWebsocketConsumer):
    """
    Handles real-time chat functionality
    """
    
    async def connect(self):
        """Handle chat WebSocket connection"""
        await self.accept()
    
    async def disconnect(self, close_code):
        """Handle chat WebSocket disconnection"""
        pass
    
    async def receive(self, text_data):
        """Handle incoming chat messages"""
        try:
            import json
            data = json.loads(text_data)
            message_type = data.get('type')
            message_data = data.get('data', {})
            
            if message_type == 'chat_message':
                await self._handle_chat_message(message_data)
            elif message_type == 'typing_indicator':
                await self._handle_typing_indicator(message_data)
            elif message_type == 'read_receipt':
                await self._handle_read_receipt(message_data)
                
        except Exception as e:
            logger.error(f"Chat message error: {e}")
    
    async def _handle_chat_message(self, data: Dict[str, Any]):
        """Handle chat message"""
        try:
            message = data.get('message')
            recipient_type = data.get('recipient_type')  # queue, agent, group
            recipient_id = data.get('recipient_id')
            sender = self.scope['user']
            
            # Validate permissions
            if not await self._can_send_message(sender, recipient_type, recipient_id):
                await self._send_error('Permission denied')
                return
            
            # Create chat message
            chat_message = {
                'id': OptimaxUtils.generate_unique_id('chat_'),
                'sender': sender.username,
                'sender_id': str(sender.id),
                'message': message,
                'recipient_type': recipient_type,
                'recipient_id': recipient_id,
                'timestamp': timezone.now().isoformat(),
                'type': 'chat_message'
            }
            
            # Broadcast to recipients
            await self._broadcast_chat_message(chat_message)
            
            # Store message (in production, would save to database)
            await self._store_chat_message(chat_message)
            
        except Exception as e:
            logger.error(f"Chat message handling error: {e}")
            await self._send_error('Failed to send message')
    
    async def _handle_typing_indicator(self, data: Dict[str, Any]):
        """Handle typing indicator"""
        try:
            is_typing = data.get('is_typing', False)
            recipient_type = data.get('recipient_type')
            recipient_id = data.get('recipient_id')
            sender = self.scope['user']
            
            typing_data = {
                'sender': sender.username,
                'sender_id': str(sender.id),
                'is_typing': is_typing,
                'recipient_type': recipient_type,
                'recipient_id': recipient_id,
                'timestamp': timezone.now().isoformat(),
                'type': 'typing_indicator'
            }
            
            await self._broadcast_to_recipients(typing_data, recipient_type, recipient_id, exclude_sender=True)
            
        except Exception as e:
            logger.error(f"Typing indicator error: {e}")
    
    async def _handle_read_receipt(self, data: Dict[str, Any]):
        """Handle read receipt"""
        try:
            message_id = data.get('message_id')
            recipient_type = data.get('recipient_type')
            recipient_id = data.get('recipient_id')
            sender = self.scope['user']
            
            receipt_data = {
                'message_id': message_id,
                'reader': sender.username,
                'reader_id': str(sender.id),
                'timestamp': timezone.now().isoformat(),
                'type': 'read_receipt'
            }
            
            await self._broadcast_to_recipients(receipt_data, recipient_type, recipient_id, exclude_sender=True)
            
        except Exception as e:
            logger.error(f"Read receipt error: {e}")
    
    async def _can_send_message(self, sender, recipient_type: str, recipient_id: str) -> bool:
        """Check if user can send message to recipient"""
        try:
            if recipient_type == 'queue':
                # Check if user has access to queue
                from queue_processor.models import Queue
                try:
                    queue = await Queue.objects.aget(name=recipient_id)
                    # In production, implement proper permission check
                    return True
                except Queue.DoesNotExist:
                    return False
                    
            elif recipient_type == 'agent':
                # Check if user can message agent
                from queue_processor.models import Agent
                try:
                    agent = await Agent.objects.aget(agent_id=recipient_id)
                    # In production, implement proper permission check
                    return True
                except Agent.DoesNotExist:
                    return False
                    
            elif recipient_type == 'group':
                # Check if user is member of group
                from .models import BroadcastGroup
                try:
                    group = await BroadcastGroup.objects.aget(name=recipient_id)
                    return str(sender.id) in group.members or not group.require_authentication
                except BroadcastGroup.DoesNotExist:
                    return False
                    
            return False
            
        except Exception as e:
            logger.error(f"Permission check error: {e}")
            return False
    
    async def _broadcast_chat_message(self, message: Dict[str, Any]):
        """Broadcast chat message to recipients"""
        try:
            recipient_type = message['recipient_type']
            recipient_id = message['recipient_id']
            
            await self._broadcast_to_recipients(message, recipient_type, recipient_id)
            
        except Exception as e:
            logger.error(f"Chat broadcast error: {e}")
    
    async def _broadcast_to_recipients(self, message: Dict[str, Any], recipient_type: str, 
                                     recipient_id: str, exclude_sender: bool = False):
        """Broadcast message to recipients"""
        try:
            from .channels import group_manager
            
            if recipient_type == 'queue':
                await group_manager.send_queue_update(recipient_id, message)
            elif recipient_type == 'agent':
                await group_manager.send_agent_update(recipient_id, message)
            elif recipient_type == 'group':
                await group_manager.send_broadcast_message(recipient_id, message)
            elif recipient_type == 'user':
                await group_manager.send_user_notification(recipient_id, message)
                
        except Exception as e:
            logger.error(f"Recipient broadcast error: {e}")
    
    async def _store_chat_message(self, message: Dict[str, Any]):
        """Store chat message (placeholder implementation)"""
        try:
            # In production, this would save to a database
            logger.debug(f"Chat message stored: {message['id']}")
        except Exception as e:
            logger.error(f"Chat message storage error: {e}")
    
    async def _send_error(self, error_message: str):
        """Send error message to client"""
        await self.send(text_data=json.dumps({
            'type': 'error',
            'data': {'message': error_message},
            'timestamp': timezone.now().isoformat()
        }))


# Helper methods for consumers

async def _create_queue_notification(queue_name: str, event_type: str, event_data: Dict[str, Any]):
    """Create notification for queue event"""
    try:
        from .models import Notification
        
        # Determine notification recipients (supervisors monitoring this queue)
        supervisors = await _get_queue_supervisors(queue_name)
        
        for supervisor in supervisors:
            notification = await Notification.objects.acreate(
                user=supervisor,
                notification_type='warning' if event_type in ['queue_full', 'service_level_breach'] else 'info',
                title=f"Queue {queue_name} - {event_type.replace('_', ' ').title()}",
                message=_get_queue_event_message(event_type, event_data),
                is_urgent=event_type in ['queue_paused', 'service_level_breach'],
                source_module='queue_processor',
                reference_id=queue_name
            )
            
            # Broadcast notification
            await event_broadcaster.broadcast_notification(
                str(supervisor.id),
                {
                    'notification_id': str(notification.id),
                    'type': notification.notification_type,
                    'title': notification.title,
                    'message': notification.message,
                    'is_urgent': notification.is_urgent,
                    'timestamp': notification.created_at.isoformat()
                }
            )
            
    except Exception as e:
        logger.error(f"Queue notification creation error: {e}")


async def _create_agent_status_notification(agent_id: str, event_data: Dict[str, Any]):
    """Create notification for agent status change"""
    try:
        from .models import Notification
        from queue_processor.models import Agent
        
        agent = await Agent.objects.aget(agent_id=agent_id)
        new_status = event_data.get('new_status')
        
        # Notify supervisors
        supervisors = await _get_agent_supervisors(agent_id)
        
        for supervisor in supervisors:
            notification = await Notification.objects.acreate(
                user=supervisor,
                notification_type='info',
                title=f"Agent {agent_id} Status Change",
                message=f"Agent {agent.full_name} is now {new_status}",
                source_module='agent_monitor',
                reference_id=agent_id
            )
            
            await event_broadcaster.broadcast_notification(
                str(supervisor.id),
                {
                    'notification_id': str(notification.id),
                    'type': notification.notification_type,
                    'title': notification.title,
                    'message': notification.message,
                    'timestamp': notification.created_at.isoformat()
                }
            )
            
    except Exception as e:
        logger.error(f"Agent status notification error: {e}")


async def _create_call_notification(event_type: str, call_data: Dict[str, Any]):
    """Create notification for call event"""
    try:
        from .models import Notification
        
        queue_name = call_data.get('queue')
        call_id = call_data.get('call_id')
        wait_time = call_data.get('wait_time', 0)
        
        supervisors = await _get_queue_supervisors(queue_name)
        
        for supervisor in supervisors:
            if event_type == 'call_abandoned':
                message = f"Call {call_id} abandoned in queue {queue_name} after {wait_time} seconds"
                notification_type = 'warning'
            elif event_type == 'call_missed':
                message = f"Call {call_id} missed in queue {queue_name}"
                notification_type = 'warning'
            elif event_type == 'long_wait_time':
                message = f"Call {call_id} waiting {wait_time} seconds in queue {queue_name}"
                notification_type = 'alert'
            else:
                continue
            
            notification = await Notification.objects.acreate(
                user=supervisor,
                notification_type=notification_type,
                title=f"Call Event - {event_type.replace('_', ' ').title()}",
                message=message,
                is_urgent=event_type in ['call_abandoned', 'long_wait_time'],
                source_module='call_monitor',
                reference_id=call_id
            )
            
            await event_broadcaster.broadcast_notification(
                str(supervisor.id),
                {
                    'notification_id': str(notification.id),
                    'type': notification.notification_type,
                    'title': notification.title,
                    'message': notification.message,
                    'is_urgent': notification.is_urgent,
                    'timestamp': notification.created_at.isoformat()
                }
            )
            
    except Exception as e:
        logger.error(f"Call notification error: {e}")


async def _create_recording_notification(recording_data: Dict[str, Any]):
    """Create notification for recording ready"""
    try:
        from .models import Notification
        
        call_id = recording_data.get('call_id')
        agent_id = recording_data.get('agent')
        
        if agent_id:
            from queue_processor.models import Agent
            try:
                agent = await Agent.objects.aget(agent_id=agent_id)
                if agent.user:
                    notification = await Notification.objects.acreate(
                        user=agent.user,
                        notification_type='success',
                        title="Recording Ready",
                        message=f"Recording for call {call_id} is now available",
                        source_module='recordings',
                        reference_id=call_id
                    )
                    
                    await event_broadcaster.broadcast_notification(
                        str(agent.user.id),
                        {
                            'notification_id': str(notification.id),
                            'type': notification.notification_type,
                            'title': notification.title,
                            'message': notification.message,
                            'timestamp': notification.created_at.isoformat()
                        }
                    )
            except Agent.DoesNotExist:
                pass
                
    except Exception as e:
        logger.error(f"Recording notification error: {e}")


async def _create_system_notification(event_type: str, event_data: Dict[str, Any], priority: str):
    """Create system notification"""
    try:
        from .models import Notification
        from django.contrib.auth.models import User
        
        # Get administrators and supervisors
        admins = await User.objects.filter(is_staff=True).alist()
        
        for admin in admins:
            notification = await Notification.objects.acreate(
                user=admin,
                notification_type='error' if priority in ['high', 'critical'] else 'warning',
                title=f"System Alert - {event_type.replace('_', ' ').title()}",
                message=event_data.get('message', 'System event occurred'),
                is_urgent=priority in ['high', 'critical'],
                source_module='system_monitor',
                reference_id=event_type
            )
            
            await event_broadcaster.broadcast_notification(
                str(admin.id),
                {
                    'notification_id': str(notification.id),
                    'type': notification.notification_type,
                    'title': notification.title,
                    'message': notification.message,
                    'is_urgent': notification.is_urgent,
                    'timestamp': notification.created_at.isoformat()
                }
            )
            
    except Exception as e:
        logger.error(f"System notification error: {e}")


def _get_queue_event_message(event_type: str, event_data: Dict[str, Any]) -> str:
    """Get human-readable message for queue event"""
    messages = {
        'queue_paused': 'Queue has been paused',
        'queue_resumed': 'Queue has been resumed',
        'queue_full': 'Queue has reached maximum capacity',
        'service_level_breach': 'Queue service level target has been breached',
        'agent_joined': 'Agent has joined the queue',
        'agent_left': 'Agent has left the queue'
    }
    return messages.get(event_type, 'Queue event occurred')


async def _get_queue_supervisors(queue_name: str):
    """Get supervisors for a queue (placeholder implementation)"""
    try:
        from django.contrib.auth.models import User
        # In production, implement proper supervisor-queue relationship
        return await User.objects.filter(is_staff=True).alist()[:5]  # Limit for demo
    except Exception as e:
        logger.error(f"Error getting queue supervisors: {e}")
        return []


async def _get_agent_supervisors(agent_id: str):
    """Get supervisors for an agent (placeholder implementation)"""
    try:
        from django.contrib.auth.models import User
        # In production, implement proper supervisor-agent relationship
        return await User.objects.filter(is_staff=True).alist()[:3]  # Limit for demo
    except Exception as e:
        logger.error(f"Error getting agent supervisors: {e}")
        return []