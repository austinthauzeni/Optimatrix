"""
Views for queue processor API
"""
import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.utils import timezone

from shared.decorators import require_permission, handle_exceptions
from .services import QueueService, AgentService, CallService, SystemStatsService
from .processors import queue_processor

logger = logging.getLogger(__name__)


class QueueRealtimeStatsView(APIView):
    """
    API view for real-time queue statistics
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, queue_name=None):
        """Get real-time statistics for queues"""
        if queue_name:
            # Single queue stats
            stats = await QueueService.get_queue_realtime_stats(queue_name)
            return Response(stats)
        else:
            # All queues stats
            from .models import Queue
            queues = await Queue.objects.filter(status='active').values_list('name', flat=True)
            
            all_stats = {}
            for queue in queues:
                stats = await QueueService.get_queue_realtime_stats(queue)
                all_stats[queue] = stats
                
            return Response(all_stats)


class ActiveCallsView(APIView):
    """
    API view for active calls
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, queue_name=None):
        """Get list of active calls"""
        active_calls = await QueueService.get_active_calls(queue_name)
        return Response(active_calls)


class RecentCallsView(APIView):
    """
    API view for recent calls
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request):
        """Get recent calls with pagination"""
        limit = int(request.GET.get('limit', 50))
        queue_name = request.GET.get('queue')
        
        recent_calls = await CallService.get_recent_calls(limit, queue_name)
        return Response(recent_calls)


class CallDetailView(APIView):
    """
    API view for call details
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, call_id):
        """Get detailed information for a specific call"""
        call_details = await CallService.get_call_details(call_id)
        
        if not call_details:
            return Response(
                {'error': 'Call not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
            
        return Response(call_details)


class AgentStatusView(APIView):
    """
    API view for agent status
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request):
        """Get current status of all agents"""
        agent_status = await AgentService.get_agent_status_list()
        return Response(agent_status)


class AgentPerformanceView(APIView):
    """
    API view for agent performance
    """
    
    @require_permission('supervisor')
    @handle_exceptions
    async def get(self, request, agent_id):
        """Get performance statistics for an agent"""
        days = int(request.GET.get('days', 30))
        
        performance = await AgentService.get_agent_performance(agent_id, days)
        
        if not performance:
            return Response(
                {'error': 'Agent not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
            
        return Response(performance)


class QueueDailyStatsView(APIView):
    """
    API view for daily queue statistics
    """
    
    @require_permission('supervisor')
    @handle_exceptions
    async def get(self, request, queue_name=None):
        """Get daily statistics for queues"""
        date_str = request.GET.get('date')
        date = timezone.datetime.fromisoformat(date_str).date() if date_str else None
        
        if queue_name:
            stats = await QueueService.get_queue_daily_stats(queue_name, date)
            return Response(stats)
        else:
            # Return stats for all queues
            from .models import Queue
            queues = await Queue.objects.filter(status='active').values_list('name', flat=True)
            
            all_stats = {}
            for queue in queues:
                stats = await QueueService.get_queue_daily_stats(queue, date)
                all_stats[queue] = stats
                
            return Response(all_stats)


class SystemOverviewView(APIView):
    """
    API view for system overview
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request):
        """Get system overview statistics"""
        overview = await SystemStatsService.get_system_overview()
        return Response(overview)


class PerformanceTrendsView(APIView):
    """
    API view for performance trends
    """
    
    @require_permission('supervisor')
    @handle_exceptions
    async def get(self, request):
        """Get performance trends"""
        days = int(request.GET.get('days', 7))
        
        trends = await SystemStatsService.get_performance_trends(days)
        return Response(trends)


class ProcessorStatusView(APIView):
    """
    API view for queue processor status
    """
    
    @require_permission('administrator')
    @handle_exceptions
    def get(self, request):
        """Get queue processor status"""
        stats = queue_processor.get_processor_stats()
        return Response(stats)


class StartProcessorView(APIView):
    """
    API view to start queue processor
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Start the queue processor"""
        if queue_processor.running:
            return Response(
                {'status': 'already_running', 'message': 'Queue processor is already running'}
            )
        
        success = await queue_processor.start_monitoring()
        
        if success:
            return Response(
                {'status': 'started', 'message': 'Queue processor started successfully'}
            )
        else:
            return Response(
                {'status': 'error', 'message': 'Failed to start queue processor'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class StopProcessorView(APIView):
    """
    API view to stop queue processor
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Stop the queue processor"""
        if not queue_processor.running:
            return Response(
                {'status': 'not_running', 'message': 'Queue processor is not running'}
            )
        
        await queue_processor.stop_monitoring()
        
        return Response(
            {'status': 'stopped', 'message': 'Queue processor stopped successfully'}
        )