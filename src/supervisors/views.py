"""
Views for supervisor portal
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

from .models import SupervisorProfile, SupervisorTeam, SupervisorDashboard, SupervisorAlert, SupervisorReport, CallMonitoringSession
from .services import SupervisorService, TeamManagementService, CallMonitoringService, AlertManagementService

logger = logging.getLogger(name)

class SupervisorDashboardView(APIView):
"""
API view for supervisor dashboard
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get supervisor dashboard data"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        dashboard_data = await SupervisorService.get_supervisor_dashboard_data(supervisor_profile)
        
        return Response(dashboard_data)
        
    except Exception as e:
        logger.error(f"Error getting supervisor dashboard: {e}")
        return Response(
            {'error': 'Failed to load dashboard'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class TeamManagementView(APIView):
"""
API view for team management
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get supervisor teams and team data"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        teams = await TeamManagementService.get_supervisor_teams(supervisor_profile)
        
        return Response(teams)
        
    except Exception as e:
        logger.error(f"Error getting supervisor teams: {e}")
        return Response(
            {'error': 'Failed to get team data'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def post(self, request):
    """Add agent to team"""
    try:
        team_id = request.data.get('team_id')
        agent_id = request.data.get('agent_id')
        
        if not team_id or not agent_id:
            return Response(
                {'error': 'Team ID and Agent ID are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await TeamManagementService.add_agent_to_team(team_id, agent_id, supervisor_profile)
        
        if success:
            return Response({
                'message': 'Agent added to team successfully',
                'team_id': team_id,
                'agent_id': agent_id
            })
        else:
            return Response(
                {'error': 'Failed to add agent to team'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error adding agent to team: {e}")
        return Response(
            {'error': 'Failed to add agent to team'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def delete(self, request):
    """Remove agent from team"""
    try:
        team_id = request.data.get('team_id')
        agent_id = request.data.get('agent_id')
        
        if not team_id or not agent_id:
            return Response(
                {'error': 'Team ID and Agent ID are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await TeamManagementService.remove_agent_from_team(team_id, agent_id, supervisor_profile)
        
        if success:
            return Response({
                'message': 'Agent removed from team successfully',
                'team_id': team_id,
                'agent_id': agent_id
            })
        else:
            return Response(
                {'error': 'Failed to remove agent from team'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error removing agent from team: {e}")
        return Response(
            {'error': 'Failed to remove agent from team'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class AgentMonitoringView(APIView):
"""
API view for agent monitoring
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get agent status and performance data"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        agent_status_summary = await SupervisorService.get_agent_status_summary(supervisor_profile)
        
        return Response(agent_status_summary)
        
    except Exception as e:
        logger.error(f"Error getting agent monitoring data: {e}")
        return Response(
            {'error': 'Failed to get agent monitoring data'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class CallMonitoringView(APIView):
"""
API view for call monitoring
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get active monitoring sessions"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        active_sessions = await CallMonitoringService.get_active_monitoring_sessions(supervisor_profile)
        
        return Response(active_sessions)
        
    except Exception as e:
        logger.error(f"Error getting active monitoring sessions: {e}")
        return Response(
            {'error': 'Failed to get monitoring sessions'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def post(self, request):
    """Start call monitoring"""
    try:
        agent_id = request.data.get('agent_id')
        call_id = request.data.get('call_id')
        monitoring_type = request.data.get('monitoring_type', 'silent')
        
        if not agent_id or not call_id:
            return Response(
                {'error': 'Agent ID and Call ID are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await CallMonitoringService.start_monitoring(supervisor_profile, agent_id, call_id, monitoring_type)
        
        if success:
            return Response({
                'message': 'Call monitoring started successfully',
                'agent_id': agent_id,
                'call_id': call_id,
                'monitoring_type': monitoring_type
            })
        else:
            return Response(
                {'error': 'Failed to start call monitoring'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error starting call monitoring: {e}")
        return Response(
            {'error': 'Failed to start call monitoring'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def delete(self, request):
    """End call monitoring"""
    try:
        monitoring_session_id = request.data.get('monitoring_session_id')
        
        if not monitoring_session_id:
            return Response(
                {'error': 'Monitoring session ID is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await CallMonitoringService.end_monitoring(monitoring_session_id, supervisor_profile)
        
        if success:
            return Response({
                'message': 'Call monitoring ended successfully',
                'monitoring_session_id': monitoring_session_id
            })
        else:
            return Response(
                {'error': 'Failed to end call monitoring'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error ending call monitoring: {e}")
        return Response(
            {'error': 'Failed to end call monitoring'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class AlertManagementView(APIView):
"""
API view for alert management
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get supervisor alerts"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        active_alerts = await SupervisorService.get_active_alerts(supervisor_profile)
        
        return Response(active_alerts)
        
    except Exception as e:
        logger.error(f"Error getting supervisor alerts: {e}")
        return Response(
            {'error': 'Failed to get alerts'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def post(self, request):
    """Create a new alert"""
    try:
        alert_data = request.data.get('alert_data', {})
        
        if not alert_data.get('title') or not alert_data.get('message'):
            return Response(
                {'error': 'Alert title and message are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await AlertManagementService.create_alert(supervisor_profile, alert_data)
        
        if success:
            return Response({
                'message': 'Alert created successfully'
            }, status=status.HTTP_201_CREATED)
        else:
            return Response(
                {'error': 'Failed to create alert'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error creating alert: {e}")
        return Response(
            {'error': 'Failed to create alert'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def put(self, request):
    """Acknowledge an alert"""
    try:
        alert_id = request.data.get('alert_id')
        
        if not alert_id:
            return Response(
                {'error': 'Alert ID is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await AlertManagementService.acknowledge_alert(alert_id, supervisor_profile)
        
        if success:
            return Response({
                'message': 'Alert acknowledged successfully',
                'alert_id': alert_id
            })
        else:
            return Response(
                {'error': 'Failed to acknowledge alert'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error acknowledging alert: {e}")
        return Response(
            {'error': 'Failed to acknowledge alert'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def patch(self, request):
    """Resolve an alert"""
    try:
        alert_id = request.data.get('alert_id')
        resolution_notes = request.data.get('resolution_notes')
        resolution_action = request.data.get('resolution_action')
        
        if not alert_id:
            return Response(
                {'error': 'Alert ID is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        success = await AlertManagementService.resolve_alert(
            alert_id, 
            supervisor_profile, 
            resolution_notes, 
            resolution_action
        )
        
        if success:
            return Response({
                'message': 'Alert resolved successfully',
                'alert_id': alert_id
            })
        else:
            return Response(
                {'error': 'Failed to resolve alert'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        
    except Exception as e:
        logger.error(f"Error resolving alert: {e}")
        return Response(
            {'error': 'Failed to resolve alert'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class QueueManagementView(APIView):
"""
API view for queue management
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get managed queues statistics"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        queue_stats = await SupervisorService.get_managed_queues_stats(supervisor_profile)
        
        return Response(queue_stats)
        
    except Exception as e:
        logger.error(f"Error getting queue statistics: {e}")
        return Response(
            {'error': 'Failed to get queue statistics'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class PerformanceAnalyticsView(APIView):
"""
API view for performance analytics
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get performance analytics data"""
    try:
        period = request.GET.get('period', 'week')  # day, week, month, quarter, year
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        performance_data = await SupervisorService.get_performance_metrics(supervisor_profile)
        
        return Response(performance_data)
        
    except Exception as e:
        logger.error(f"Error getting performance analytics: {e}")
        return Response(
            {'error': 'Failed to get performance analytics'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
class ReportManagementView(APIView):
"""
API view for report management
"""
permission_classes = [IsAuthenticated]

@handle_exceptions
async def get(self, request):
    """Get supervisor reports"""
    try:
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        reports = await SupervisorReport.objects.filter(
            supervisor=supervisor_profile
        ).values(
            'id', 'name', 'report_type', 'format', 'schedule', 
            'is_active', 'last_run', 'last_status'
        )
        
        return Response(list(reports))
        
    except Exception as e:
        logger.error(f"Error getting supervisor reports: {e}")
        return Response(
            {'error': 'Failed to get reports'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@handle_exceptions
async def post(self, request):
    """Generate a report"""
    try:
        report_config = request.data.get('report_config', {})
        
        if not report_config.get('name') or not report_config.get('report_type'):
            return Response(
                {'error': 'Report name and type are required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        supervisor_profile = await SupervisorService.get_supervisor_profile(request.user)
        
        if not supervisor_profile:
            return Response(
                {'error': 'Supervisor profile not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Create report (implementation would generate the actual report)
        report = await SupervisorReport.objects.acreate(
            supervisor=supervisor_profile,
            name=report_config['name'],
            report_type=report_config['report_type'],
            format=report_config.get('format', 'pdf'),
            parameters=report_config.get('parameters', {}),
            columns=report_config.get('columns', []),
            filters=report_config.get('filters', {})
        )
        
        return Response({
            'message': 'Report generation started',
            'report_id': str(report.id)
        }, status=status.HTTP_201_CREATED)
        
    except Exception as e:
        logger.error(f"Error generating report: {e}")
        return Response(
            {'error': 'Failed to generate report'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@login_required
def supervisor_dashboard(request):
"""Render supervisor dashboard page"""
return render(request, 'supervisors/dashboard.html')

@login_required
def team_management(request):
"""Render team management page"""
return render(request, 'supervisors/team_management.html')

@login_required
def agent_monitoring(request):
"""Render agent monitoring page"""
return render(request, 'supervisors/agent_monitoring.html')

@login_required
def call_monitoring(request):
"""Render call monitoring page"""
return render(request, 'supervisors/call_monitoring.html')

@login_required
def alert_management(request):
"""Render alert management page"""
return render(request, 'supervisors/alert_management.html')

@login_required
def performance_analytics(request):
"""Render performance analytics page"""
return render(request, 'supervisors/performance_analytics.html')

@login_required
def report_management(request):
"""Render report management page"""
return render(request, 'supervisors/report_management.html')