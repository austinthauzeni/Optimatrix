"""
Views for agent portal
"""
import logging
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from shared.decorators import require_permission, handle_exceptions
from shared.utils import OptimaxUtils

from .models import AgentProfile, AgentSession, AgentBreak, AgentQueueAssignment, AgentPerformance, AgentNote, AgentGoal
from .services import AgentService, CallService, StatusService
from queue_processor.services import QueueService, CallService as QueueCallService

logger = logging.getLogger(__name__)


class AgentDashboardView(APIView):
    """
    API view for agent dashboard
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent dashboard data"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Get real-time statistics
            dashboard_data = await AgentService.get_agent_dashboard_data(agent_profile)
            
            return Response(dashboard_data)
            
        except Exception as e:
            logger.error(f"Error getting agent dashboard: {e}")
            return Response(
                {'error': 'Failed to load dashboard'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentStatusView(APIView):
    """
    API view for managing agent status
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get current agent status"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            status_data = await StatusService.get_agent_status(agent_profile.agent_id)
            
            return Response(status_data)
            
        except Exception as e:
            logger.error(f"Error getting agent status: {e}")
            return Response(
                {'error': 'Failed to get agent status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def post(self, request):
        """Update agent status"""
        try:
            new_status = request.data.get('status')
            reason = request.data.get('reason', '')
            queue_name = request.data.get('queue')
            
            if not new_status:
                return Response(
                    {'error': 'Status is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success = await StatusService.update_agent_status(
                agent_profile.agent_id,
                new_status,
                reason,
                queue_name
            )
            
            if success:
                return Response({
                    'message': 'Status updated successfully',
                    'status': new_status,
                    'timestamp': timezone.now().isoformat()
                })
            else:
                return Response(
                    {'error': 'Failed to update status'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error updating agent status: {e}")
            return Response(
                {'error': 'Failed to update status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentQueuesView(APIView):
    """
    API view for agent queue management
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent's assigned queues"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            queues = await AgentService.get_agent_queues(agent_profile)
            
            return Response(queues)
            
        except Exception as e:
            logger.error(f"Error getting agent queues: {e}")
            return Response(
                {'error': 'Failed to get agent queues'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def post(self, request):
        """Pause/resume queue assignment"""
        try:
            queue_name = request.data.get('queue_name')
            action = request.data.get('action')  # 'pause' or 'resume'
            reason = request.data.get('reason', '')
            
            if not queue_name or not action:
                return Response(
                    {'error': 'Queue name and action are required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success = await AgentService.manage_queue_assignment(
                agent_profile,
                queue_name,
                action,
                reason
            )
            
            if success:
                return Response({
                    'message': f'Queue {action}d successfully',
                    'queue': queue_name,
                    'action': action
                })
            else:
                return Response(
                    {'error': f'Failed to {action} queue'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error managing queue assignment: {e}")
            return Response(
                {'error': 'Failed to manage queue assignment'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentCallsView(APIView):
    """
    API view for agent call management
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent's current and recent calls"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            current_call = await CallService.get_current_call(agent_profile.agent_id)
            recent_calls = await CallService.get_recent_calls(agent_profile.agent_id, limit=10)
            
            return Response({
                'current_call': current_call,
                'recent_calls': recent_calls
            })
            
        except Exception as e:
            logger.error(f"Error getting agent calls: {e}")
            return Response(
                {'error': 'Failed to get agent calls'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def post(self, request):
        """Perform call action"""
        try:
            action = request.data.get('action')
            call_id = request.data.get('call_id')
            parameters = request.data.get('parameters', {})
            
            if not action or not call_id:
                return Response(
                    {'error': 'Action and call ID are required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success = await CallService.perform_call_action(
                agent_profile.agent_id,
                call_id,
                action,
                parameters
            )
            
            if success:
                return Response({
                    'message': 'Call action performed successfully',
                    'action': action,
                    'call_id': call_id
                })
            else:
                return Response(
                    {'error': 'Failed to perform call action'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error performing call action: {e}")
            return Response(
                {'error': 'Failed to perform call action'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentBreakView(APIView):
    """
    API view for agent break management
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent's current and recent breaks"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            current_break = await AgentService.get_current_break(agent_profile)
            recent_breaks = await AgentService.get_recent_breaks(agent_profile, limit=10)
            break_limits = await AgentService.get_break_limits(agent_profile)
            
            return Response({
                'current_break': current_break,
                'recent_breaks': recent_breaks,
                'break_limits': break_limits
            })
            
        except Exception as e:
            logger.error(f"Error getting agent breaks: {e}")
            return Response(
                {'error': 'Failed to get agent breaks'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def post(self, request):
        """Start a break"""
        try:
            break_type = request.data.get('break_type')
            scheduled_duration = request.data.get('scheduled_duration', 900)  # Default 15 minutes
            reason = request.data.get('reason', '')
            
            if not break_type:
                return Response(
                    {'error': 'Break type is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Check if agent can take break
            can_take_break, message = await AgentService.can_take_break(agent_profile, break_type)
            
            if not can_take_break:
                return Response(
                    {'error': message},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            break_session = await AgentService.start_break(
                agent_profile,
                break_type,
                scheduled_duration,
                reason
            )
            
            if break_session:
                return Response({
                    'message': 'Break started successfully',
                    'break_id': str(break_session.id),
                    'break_type': break_type,
                    'scheduled_duration': scheduled_duration,
                    'start_time': break_session.start_time.isoformat()
                }, status=status.HTTP_201_CREATED)
            else:
                return Response(
                    {'error': 'Failed to start break'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error starting break: {e}")
            return Response(
                {'error': 'Failed to start break'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def put(self, request):
        """End current break"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success = await AgentService.end_current_break(agent_profile)
            
            if success:
                return Response({
                    'message': 'Break ended successfully',
                    'timestamp': timezone.now().isoformat()
                })
            else:
                return Response(
                    {'error': 'No active break found'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
        except Exception as e:
            logger.error(f"Error ending break: {e}")
            return Response(
                {'error': 'Failed to end break'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentPerformanceView(APIView):
    """
    API view for agent performance data
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent performance statistics"""
        try:
            period = request.GET.get('period', 'today')  # today, week, month, quarter, year
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            performance_data = await AgentService.get_performance_data(agent_profile, period)
            
            return Response(performance_data)
            
        except Exception as e:
            logger.error(f"Error getting agent performance: {e}")
            return Response(
                {'error': 'Failed to get performance data'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentGoalsView(APIView):
    """
    API view for agent goals
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent goals"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            goals = await AgentService.get_agent_goals(agent_profile)
            
            return Response(goals)
            
        except Exception as e:
            logger.error(f"Error getting agent goals: {e}")
            return Response(
                {'error': 'Failed to get agent goals'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentNotesView(APIView):
    """
    API view for agent notes
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent notes"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            notes = await AgentService.get_agent_notes(agent_profile)
            
            return Response(notes)
            
        except Exception as e:
            logger.error(f"Error getting agent notes: {e}")
            return Response(
                {'error': 'Failed to get agent notes'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def post(self, request):
        """Create agent note"""
        try:
            title = request.data.get('title')
            content = request.data.get('content')
            note_type = request.data.get('note_type', 'general')
            is_private = request.data.get('is_private', True)
            
            if not title or not content:
                return Response(
                    {'error': 'Title and content are required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            note = await AgentService.create_agent_note(
                agent_profile,
                request.user,
                title,
                content,
                note_type,
                is_private
            )
            
            if note:
                return Response({
                    'message': 'Note created successfully',
                    'note_id': str(note.id)
                }, status=status.HTTP_201_CREATED)
            else:
                return Response(
                    {'error': 'Failed to create note'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error creating agent note: {e}")
            return Response(
                {'error': 'Failed to create note'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AgentSettingsView(APIView):
    """
    API view for agent settings
    """
    permission_classes = [IsAuthenticated]
    
    @handle_exceptions
    async def get(self, request):
        """Get agent settings"""
        try:
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            settings = await AgentService.get_agent_settings(agent_profile)
            
            return Response(settings)
            
        except Exception as e:
            logger.error(f"Error getting agent settings: {e}")
            return Response(
                {'error': 'Failed to get agent settings'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @handle_exceptions
    async def put(self, request):
        """Update agent settings"""
        try:
            settings_data = request.data.get('settings', {})
            
            agent_profile = await AgentService.get_agent_profile(request.user)
            
            if not agent_profile:
                return Response(
                    {'error': 'Agent profile not found'}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success = await AgentService.update_agent_settings(agent_profile, settings_data)
            
            if success:
                return Response({
                    'message': 'Settings updated successfully'
                })
            else:
                return Response(
                    {'error': 'Failed to update settings'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
        except Exception as e:
            logger.error(f"Error updating agent settings: {e}")
            return Response(
                {'error': 'Failed to update settings'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# Template views for rendering HTML pages

@login_required
def agent_dashboard(request):
    """Render agent dashboard page"""
    return render(request, 'agents/dashboard.html')

@login_required
def agent_calls(request):
    """Render agent calls page"""
    return render(request, 'agents/calls.html')

@login_required
def agent_performance(request):
    """Render agent performance page"""
    return render(request, 'agents/performance.html')

@login_required
def agent_settings(request):
    """Render agent settings page"""
    return render(request, 'agents/settings.html')

@login_required
def agent_help(request):
    """Render agent help page"""
    return render(request, 'agents/help.html')