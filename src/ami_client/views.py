"""
Views for AMI client API
"""
import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.utils import timezone

from shared.decorators import require_permission, handle_exceptions
from .services import (
    AMIConnectionService, 
    AMIActionService, 
    AMIStatsService, 
    AMIMonitoringService
)
from .models import AMIConnection, AMIEvent, AMIAction, AMIChannel, AMIPeer

logger = logging.getLogger(__name__)


class AMIConnectionListView(APIView):
    """
    API view for AMI connections
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get list of all AMI connections"""
        connections = await AMIConnection.objects.all().values()
        return Response(list(connections))
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Create new AMI connection"""
        data = request.data
        
        connection = await AMIConnection.objects.acreate(
            name=data['name'],
            host=data['host'],
            port=data.get('port', 5038),
            username=data['username'],
            password=data['password'],  # Note: Password should be encrypted
            enabled=data.get('enabled', True),
            auto_reconnect=data.get('auto_reconnect', True),
            reconnect_interval=data.get('reconnect_interval', 30),
            event_timeout=data.get('event_timeout', 30),
            ping_interval=data.get('ping_interval', 60)
        )
        
        return Response({
            'id': str(connection.id),
            'name': connection.name,
            'message': 'AMI connection created successfully'
        }, status=status.HTTP_201_CREATED)


class AMIConnectionDetailView(APIView):
    """
    API view for specific AMI connection
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request, connection_name):
        """Get AMI connection details"""
        connection = await AMIConnection.objects.aget(name=connection_name)
        
        return Response({
            'id': str(connection.id),
            'name': connection.name,
            'host': connection.host,
            'port': connection.port,
            'username': connection.username,
            'enabled': connection.enabled,
            'status': connection.status,
            'last_connected': connection.last_connected,
            'last_disconnected': connection.last_disconnected,
            'connection_count': connection.connection_count,
            'error_count': connection.error_count,
            'auto_reconnect': connection.auto_reconnect,
            'reconnect_interval': connection.reconnect_interval,
            'event_timeout': connection.event_timeout,
            'ping_interval': connection.ping_interval,
            'created_at': connection.created_at,
            'updated_at': connection.updated_at,
        })
    
    @require_permission('administrator')
    @handle_exceptions
    async def put(self, request, connection_name):
        """Update AMI connection"""
        data = request.data
        
        connection = await AMIConnection.objects.aget(name=connection_name)
        
        # Update fields
        updatable_fields = ['host', 'port', 'username', 'password', 'enabled', 
                           'auto_reconnect', 'reconnect_interval', 'event_timeout', 'ping_interval']
        
        for field in updatable_fields:
            if field in data:
                setattr(connection, field, data[field])
        
        await connection.asave()
        
        return Response({
            'message': 'AMI connection updated successfully'
        })
    
    @require_permission('administrator')
    @handle_exceptions
    async def delete(self, request, connection_name):
        """Delete AMI connection"""
        connection = await AMIConnection.objects.aget(name=connection_name)
        
        # Stop connection if active
        await AMIConnectionService.stop_connection(connection_name)
        
        await connection.adelete()
        
        return Response({
            'message': 'AMI connection deleted successfully'
        })


class StartConnectionView(APIView):
    """
    API view to start AMI connection
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request, connection_name):
        """Start AMI connection"""
        success = await AMIConnectionService.start_connection(connection_name)
        
        if success:
            return Response({
                'status': 'started',
                'message': f'AMI connection {connection_name} started successfully'
            })
        else:
            return Response({
                'status': 'error',
                'message': f'Failed to start AMI connection {connection_name}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class StopConnectionView(APIView):
    """
    API view to stop AMI connection
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request, connection_name):
        """Stop AMI connection"""
        await AMIConnectionService.stop_connection(connection_name)
        
        return Response({
            'status': 'stopped',
            'message': f'AMI connection {connection_name} stopped successfully'
        })


class ConnectionStatusView(APIView):
    """
    API view for connection status
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request, connection_name):
        """Get connection status"""
        status = await AMIConnectionService.get_connection_status(connection_name)
        return Response(status)


class AMIActionListView(APIView):
    """
    API view for AMI actions
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get recent AMI actions"""
        connection_name = request.GET.get('connection')
        limit = int(request.GET.get('limit', 50))
        
        actions = await AMIActionService.get_recent_actions(connection_name, limit)
        return Response(actions)


class ExecuteActionView(APIView):
    """
    API view to execute AMI action
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Execute AMI action"""
        data = request.data
        
        connection_name = data.get('connection')
        action_type = data.get('action_type')
        parameters = data.get('parameters', {})
        
        if not connection_name or not action_type:
            return Response({
                'error': 'Connection name and action type are required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        action = await AMIActionService.execute_action(connection_name, action_type, parameters)
        
        if action:
            return Response({
                'action_id': action.action_id,
                'status': action.status,
                'message': 'AMI action executed successfully'
            })
        else:
            return Response({
                'error': 'Failed to execute AMI action'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class AMIActionDetailView(APIView):
    """
    API view for specific AMI action
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request, action_id):
        """Get AMI action details"""
        status = await AMIActionService.get_action_status(action_id)
        return Response(status)


class RecentEventsView(APIView):
    """
    API view for recent AMI events
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get recent AMI events"""
        limit = int(request.GET.get('limit', 50))
        event_type = request.GET.get('event_type')
        
        query = AMIEvent.objects.all().order_by('-timestamp')
        
        if event_type:
            query = query.filter(event_type=event_type)
            
        events = await query.values()[:limit]
        return Response(list(events))


class EventStatsView(APIView):
    """
    API view for event statistics
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get event statistics"""
        hours = int(request.GET.get('hours', 24))
        
        stats = await AMIStatsService.get_event_stats(hours)
        return Response(stats)


class ActiveChannelsView(APIView):
    """
    API view for active channels
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get active channels"""
        channels = await AMIChannel.objects.filter(is_active=True).order_by('-last_update').values()
        return Response(list(channels))


class ChannelStatsView(APIView):
    """
    API view for channel statistics
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get channel statistics"""
        stats = await AMIStatsService.get_channel_stats()
        return Response(stats)


class PeerListView(APIView):
    """
    API view for peers
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get all peers"""
        peers = await AMIPeer.objects.all().order_by('peer_name').values()
        return Response(list(peers))


class PeerStatsView(APIView):
    """
    API view for peer statistics
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get peer statistics"""
        stats = await AMIStatsService.get_peer_stats()
        return Response(stats)


class AMIRealtimeStatsView(APIView):
    """
    API view for real-time AMI statistics
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get real-time AMI statistics"""
        stats = await AMIStatsService.get_realtime_stats()
        return Response(stats)


class SystemHealthView(APIView):
    """
    API view for system health
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get AMI system health"""
        health = await AMIMonitoringService.get_system_health()
        return Response(health)


class DataCleanupView(APIView):
    """
    API view for data cleanup
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Clean up old AMI data"""
        days = int(request.data.get('days', 30))
        
        await AMIMonitoringService.cleanup_old_data(days)
        
        return Response({
            'message': f'AMI data older than {days} days cleaned up successfully'
        })