"""
Service layer for AMI client operations
"""
import logging
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from django.utils import timezone
from django.core.cache import cache

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import handle_exceptions, cache_result
from shared.constants import CACHE_KEYS

from .models import AMIConnection, AMIEvent, AMIAction, AMIChannel, AMIPeer
from .client import AMIClient

logger = logging.getLogger(__name__)


class AMIConnectionService:
    """
    Service for managing AMI connections
    """
    
    _clients = {}  # Store AMI client instances by connection name
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def start_connection(connection_name: str) -> bool:
        """
        Start AMI connection
        """
        try:
            connection = await AMIConnection.objects.aget(name=connection_name)
            
            if not connection.enabled:
                logger.warning(f"AMI connection {connection_name} is disabled")
                return False
            
            # Create AMI client
            client = AMIClient({
                'host': connection.host,
                'port': connection.port,
                'username': connection.username,
                'password': connection.password  # Note: Password should be stored securely
            })
            
            # Connect to AMI
            success = await client.connect()
            
            if success:
                # Store client
                AMIConnectionService._clients[connection_name] = client
                
                # Update connection status
                connection.mark_connected()
                
                # Start listening for events
                asyncio.create_task(client.start_listening())
                
                logger.info(f"AMI connection {connection_name} started successfully")
                return True
            else:
                connection.mark_disconnected("Connection failed")
                logger.error(f"Failed to start AMI connection {connection_name}")
                return False
                
        except AMIConnection.DoesNotExist:
            logger.error(f"AMI connection not found: {connection_name}")
            return False
        except Exception as e:
            logger.error(f"Error starting AMI connection {connection_name}: {e}")
            return False
    
    @staticmethod
    @handle_exceptions
    async def stop_connection(connection_name: str):
        """
        Stop AMI connection
        """
        try:
            if connection_name in AMIConnectionService._clients:
                client = AMIConnectionService._clients[connection_name]
                
                # Stop listening and disconnect
                await client.stop_listening()
                await client.disconnect()
                
                # Remove client
                del AMIConnectionService._clients[connection_name]
                
                # Update connection status
                connection = await AMIConnection.objects.aget(name=connection_name)
                connection.mark_disconnected("Stopped by user")
                
                logger.info(f"AMI connection {connection_name} stopped")
            else:
                logger.warning(f"AMI connection {connection_name} not found in active clients")
                
        except AMIConnection.DoesNotExist:
            logger.error(f"AMI connection not found: {connection_name}")
        except Exception as e:
            logger.error(f"Error stopping AMI connection {connection_name}: {e}")
    
    @staticmethod
    @handle_exceptions(default_response=None)
    def get_client(connection_name: str) -> Optional[AMIClient]:
        """
        Get AMI client instance
        """
        return AMIConnectionService._clients.get(connection_name)
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_connection_status(connection_name: str) -> Dict[str, Any]:
        """
        Get connection status
        """
        try:
            connection = await AMIConnection.objects.aget(name=connection_name)
            client = AMIConnectionService.get_client(connection_name)
            
            status = {
                'name': connection.name,
                'host': connection.host,
                'port': connection.port,
                'enabled': connection.enabled,
                'status': connection.status,
                'last_connected': connection.last_connected,
                'last_disconnected': connection.last_disconnected,
                'connection_count': connection.connection_count,
                'error_count': connection.error_count,
                'auto_reconnect': connection.auto_reconnect,
            }
            
            if client:
                client_status = client.get_connection_status()
                status.update(client_status)
            
            return status
            
        except AMIConnection.DoesNotExist:
            return {'error': 'Connection not found'}
        except Exception as e:
            logger.error(f"Error getting connection status: {e}")
            return {'error': str(e)}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_all_connections_status() -> List[Dict[str, Any]]:
        """
        Get status of all connections
        """
        connections = await AMIConnection.objects.all().values()
        
        status_list = []
        for connection in connections:
            status = await AMIConnectionService.get_connection_status(connection['name'])
            status_list.append(status)
            
        return status_list


class AMIActionService:
    """
    Service for executing AMI actions
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def execute_action(connection_name: str, action_type: str, 
                           parameters: Dict[str, Any]) -> Optional[AMIAction]:
        """
        Execute AMI action
        """
        try:
            client = AMIConnectionService.get_client(connection_name)
            if not client:
                logger.error(f"Cannot execute action: AMI connection {connection_name} not active")
                return None
            
            connection = await AMIConnection.objects.aget(name=connection_name)
            
            # Create action record
            action = await AMIAction.objects.acreate(
                action_type=action_type,
                action_id=OptimaxUtils.generate_unique_id('action_'),
                connection=connection,
                parameters=parameters,
                status='pending'
            )
            
            # Map action type to client method
            action_methods = {
                'Originate': client.originate_call,
                'Hangup': client.hangup_call,
                'QueueAdd': client.queue_add,
                'QueueRemove': client.queue_remove,
                'Pause': client.pause_queue_member,
                'Unpause': client.unpause_queue_member,
                'Redirect': client.redirect_call,
                'Monitor': client.start_monitor,
                'StopMonitor': client.stop_monitor,
                'Status': client.get_channel_status,
                'QueueStatus': client.get_queue_status,
                'Command': client.execute_cli_command,
                'GetVar': client.get_variable,
                'SetVar': client.set_variable,
            }
            
            method = action_methods.get(action_type)
            if not method:
                logger.error(f"Unknown action type: {action_type}")
                action.status = 'error'
                action.error_message = f"Unknown action type: {action_type}"
                await action.asave()
                return action
            
            # Execute action
            action.mark_sent()
            response = await method(**parameters)
            
            if response:
                action.mark_completed(response_data=response)
            else:
                action.mark_completed(error_message="No response received")
            
            return action
            
        except Exception as e:
            logger.error(f"Error executing AMI action: {e}")
            
            # Update action status
            try:
                action = await AMIAction.objects.aget(action_id=parameters.get('ActionID'))
                action.mark_completed(error_message=str(e))
            except:
                pass
            
            return None
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_recent_actions(connection_name: str = None, limit: int = 50) -> List[Dict[str, Any]]:
        """
        Get recent AMI actions
        """
        query = AMIAction.objects.all().order_by('-created_at')
        
        if connection_name:
            connection = await AMIConnection.objects.aget(name=connection_name)
            query = query.filter(connection=connection)
            
        actions = await query.values()[:limit]
        return list(actions)
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_action_status(action_id: str) -> Dict[str, Any]:
        """
        Get action status
        """
        try:
            action = await AMIAction.objects.aget(action_id=action_id)
            
            return {
                'action_id': action.action_id,
                'action_type': action.action_type,
                'status': action.status,
                'parameters': action.parameters,
                'response': action.response,
                'error_message': action.error_message,
                'sent_at': action.sent_at,
                'completed_at': action.completed_at,
                'created_at': action.created_at,
            }
            
        except AMIAction.DoesNotExist:
            return {'error': 'Action not found'}
        except Exception as e:
            logger.error(f"Error getting action status: {e}")
            return {'error': str(e)}


class AMIStatsService:
    """
    Service for AMI statistics
    """
    
    @staticmethod
    @cache_result(timeout=60)  # Cache for 1 minute
    @handle_exceptions(default_response={})
    async def get_realtime_stats() -> Dict[str, Any]:
        """
        Get real-time AMI statistics
        """
        try:
            # Active channels count
            active_channels = await AMIChannel.objects.filter(is_active=True).acount()
            
            # Recent events count (last 5 minutes)
            five_minutes_ago = timezone.now() - timedelta(minutes=5)
            recent_events = await AMIEvent.objects.filter(
                timestamp__gte=five_minutes_ago
            ).acount()
            
            # Active peers count
            active_peers = await AMIPeer.objects.filter(is_registered=True).acount()
            
            # Pending actions count
            pending_actions = await AMIAction.objects.filter(status='pending').acount()
            
            # Active connections count
            active_connections = await AMIConnection.objects.filter(status='connected').acount()
            
            return {
                'active_channels': active_channels,
                'recent_events_5min': recent_events,
                'active_peers': active_peers,
                'pending_actions': pending_actions,
                'active_connections': active_connections,
                'timestamp': timezone.now().isoformat(),
            }
            
        except Exception as e:
            logger.error(f"Error getting AMI realtime stats: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_event_stats(hours: int = 24) -> List[Dict[str, Any]]:
        """
        Get event statistics for the last N hours
        """
        end_time = timezone.now()
        start_time = end_time - timedelta(hours=hours)
        
        try:
            # Get events grouped by hour and type
            events = await AMIEvent.objects.filter(
                timestamp__range=(start_time, end_time)
            ).values('event_type').annotate(
                count=Count('id')
            ).order_by('-count')
            
            return list(events)
            
        except Exception as e:
            logger.error(f"Error getting event stats: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_channel_stats() -> Dict[str, Any]:
        """
        Get channel statistics
        """
        try:
            # Channels by state
            channels_by_state = await AMIChannel.objects.filter(
                is_active=True
            ).values('state').annotate(
                count=Count('id')
            ).order_by('-count')
            
            # Top channels by duration
            top_channels = await AMIChannel.objects.filter(
                is_active=True
            ).order_by('-duration').values('channel_name', 'caller_id', 'duration', 'state')[:10]
            
            return {
                'channels_by_state': list(channels_by_state),
                'top_channels_by_duration': list(top_channels),
            }
            
        except Exception as e:
            logger.error(f"Error getting channel stats: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_peer_stats() -> Dict[str, Any]:
        """
        Get peer statistics
        """
        try:
            # Peers by status
            peers_by_status = await AMIPeer.objects.all().values('status').annotate(
                count=Count('id')
            ).order_by('-count')
            
            # Peers by type
            peers_by_type = await AMIPeer.objects.all().values('peer_type').annotate(
                count=Count('id')
            ).order_by('-count')
            
            # Top peers by call count
            top_peers = await AMIPeer.objects.all().order_by('-call_count').values(
                'peer_name', 'peer_type', 'call_count', 'total_call_time', 'status'
            )[:10]
            
            return {
                'peers_by_status': list(peers_by_status),
                'peers_by_type': list(peers_by_type),
                'top_peers': list(top_peers),
            }
            
        except Exception as e:
            logger.error(f"Error getting peer stats: {e}")
            return {}


class AMIMonitoringService:
    """
    Service for AMI monitoring and health checks
    """
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def check_connection_health(connection_name: str) -> bool:
        """
        Check AMI connection health
        """
        try:
            client = AMIConnectionService.get_client(connection_name)
            if not client:
                return False
            
            # Send ping to check connection
            response = await client._send_ping()
            return response is not None
            
        except Exception as e:
            logger.error(f"Error checking connection health: {e}")
            return False
    
    @staticmethod
    @handle_exceptions
    async def cleanup_old_data(days: int = 30):
        """
        Clean up old AMI data
        """
        try:
            cutoff_date = timezone.now() - timedelta(days=days)
            
            # Delete old events
            events_deleted = await AMIEvent.objects.filter(
                timestamp__lt=cutoff_date
            ).adelete()
            
            # Delete old actions
            actions_deleted = await AMIAction.objects.filter(
                created_at__lt=cutoff_date
            ).adelete()
            
            # Delete inactive channels (more than 1 day old)
            channels_cutoff = timezone.now() - timedelta(days=1)
            channels_deleted = await AMIChannel.objects.filter(
                is_active=False,
                last_update__lt=channels_cutoff
            ).adelete()
            
            logger.info(f"AMI data cleanup: {events_deleted[0]} events, {actions_deleted[0]} actions, {channels_deleted[0]} channels deleted")
            
        except Exception as e:
            logger.error(f"Error cleaning up AMI data: {e}")
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_system_health() -> Dict[str, Any]:
        """
        Get AMI system health status
        """
        try:
            # Check all connections
            connections = await AMIConnection.objects.filter(enabled=True).values()
            
            health_status = {
                'timestamp': timezone.now().isoformat(),
                'total_connections': len(connections),
                'connected_connections': 0,
                'connection_health': {},
                'overall_status': 'healthy'
            }
            
            for connection in connections:
                connection_name = connection['name']
                is_healthy = await AMIMonitoringService.check_connection_health(connection_name)
                
                health_status['connection_health'][connection_name] = {
                    'enabled': connection['enabled'],
                    'status': connection['status'],
                    'healthy': is_healthy,
                    'last_connected': connection['last_connected'],
                    'error_count': connection['error_count']
                }
                
                if is_healthy:
                    health_status['connected_connections'] += 1
            
            # Determine overall status
            if health_status['connected_connections'] == 0:
                health_status['overall_status'] = 'critical'
            elif health_status['connected_connections'] < health_status['total_connections']:
                health_status['overall_status'] = 'degraded'
            
            return health_status
            
        except Exception as e:
            logger.error(f"Error getting AMI system health: {e}")
            return {'error': str(e), 'overall_status': 'unknown'}