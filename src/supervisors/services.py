"""
Service layer for supervisor portal operations
"""
import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Count, Avg, Sum, Q

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import handle_exceptions, cache_result
from shared.constants import AGENT_STATUS, CALL_STATUS, CACHE_KEYS

from .models import SupervisorProfile, SupervisorTeam, SupervisorDashboard, SupervisorAlert, SupervisorReport, CallMonitoringSession
from agents.models import AgentProfile, AgentPerformance
from queue_processor.models import Queue, CallSession, Agent as QueueAgent
from queue_processor.services import QueueService, AgentService as QueueAgentService, CallService as QueueCallService
from ami_client.services import AMIActionService
from realtime.services import RealTimeService, NotificationService

logger = logging.getLogger(name)

class SupervisorService:
"""
Service for supervisor-related operations
"""

@staticmethod
@handle_exceptions(default_response=None)
async def get_supervisor_profile(user: User) -> Optional[SupervisorProfile]:
    """Get supervisor profile for user"""
    try:
        return await SupervisorProfile.objects.select_related('user').aget(user=user)
    except SupervisorProfile.DoesNotExist:
        logger.warning(f"Supervisor profile not found for user: {user.username}")
        return None
    except Exception as e:
        logger.error(f"Error getting supervisor profile: {e}")
        return None

@staticmethod
@handle_exceptions(default_response={})
async def get_supervisor_dashboard_data(supervisor_profile: SupervisorProfile) -> Dict[str, Any]:
    """Get comprehensive dashboard data for supervisor"""
    with PerformanceTimer(f"Get dashboard data for {supervisor_profile.supervisor_id}"):
        try:
            # Get team overview
            team_overview = await SupervisorService.get_team_overview(supervisor_profile)
            
            # Get real-time queue statistics
            queue_stats = await SupervisorService.get_managed_queues_stats(supervisor_profile)
            
            # Get agent status summary
            agent_status_summary = await SupervisorService.get_agent_status_summary(supervisor_profile)
            
            # Get active alerts
            active_alerts = await SupervisorService.get_active_alerts(supervisor_profile)
            
            # Get recent calls
            recent_calls = await SupervisorService.get_recent_team_calls(supervisor_profile, limit=10)
            
            # Get performance metrics
            performance_metrics = await SupervisorService.get_performance_metrics(supervisor_profile)
            
            dashboard_data = {
                'supervisor': {
                    'id': supervisor_profile.supervisor_id,
                    'name': supervisor_profile.full_name,
                    'level': supervisor_profile.level,
                    'team': supervisor_profile.team,
                    'managed_agents_count': supervisor_profile.managed_agents_count,
                    'managed_queues_count': supervisor_profile.managed_queues_count
                },
                'team_overview': team_overview,
                'queue_statistics': queue_stats,
                'agent_status_summary': agent_status_summary,
                'active_alerts': active_alerts,
                'recent_calls': recent_calls,
                'performance_metrics': performance_metrics,
                'timestamp': timezone.now().isoformat()
            }
            
            return dashboard_data
            
        except Exception as e:
            logger.error(f"Error getting supervisor dashboard data: {e}")
            return {}

@staticmethod
@handle_exceptions(default_response={})
async def get_team_overview(supervisor_profile: SupervisorProfile) -> Dict[str, Any]:
    """Get team overview statistics"""
    try:
        managed_agents = supervisor_profile.managed_agents
        managed_queues = supervisor_profile.managed_queues
        
        # Get agent status counts
        status_counts = {}
        for status in AGENT_STATUS.values():
            status_counts[status] = 0
        
        for agent_id in managed_agents:
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            status = cache.get(cache_key, AGENT_STATUS['LOGGED_OUT'])
            status_counts[status] = status_counts.get(status, 0) + 1
        
        # Get queue statistics
        queue_calls = {}
        for queue_name in managed_queues:
            stats = await QueueService.get_queue_realtime_stats(queue_name)
            queue_calls[queue_name] = stats.get('active_calls', 0)
        
        # Calculate team performance
        today = timezone.now().date()
        today_start = timezone.make_aware(datetime.combine(today, datetime.min.time()))
        
        team_calls = await CallSession.objects.filter(
            queue__in=managed_queues,
            start_time__gte=today_start
        ).aggregate(
            total_calls=Count('id'),
            answered_calls=Count('id', filter=Q(status=CALL_STATUS['COMPLETED'])),
            abandoned_calls=Count('id', filter=Q(status=CALL_STATUS['ABANDONED'])),
            total_talk_time=Sum('duration')
        )
        
        total_calls = team_calls['total_calls'] or 0
        answered_calls = team_calls['answered_calls'] or 0
        abandoned_calls = team_calls['abandoned_calls'] or 0
        total_talk_time = team_calls['total_talk_time'] or 0
        
        answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
        abandonment_rate = (abandoned_calls / total_calls * 100) if total_calls > 0 else 0
        avg_handle_time = (total_talk_time / answered_calls) if answered_calls > 0 else 0
        
        return {
            'total_agents': len(managed_agents),
            'status_counts': status_counts,
            'active_queues': len(managed_queues),
            'queue_calls': queue_calls,
            'today_performance': {
                'total_calls': total_calls,
                'answered_calls': answered_calls,
                'abandoned_calls': abandoned_calls,
                'answer_rate': round(answer_rate, 2),
                'abandonment_rate': round(abandonment_rate, 2),
                'average_handle_time': int(avg_handle_time)
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting team overview: {e}")
        return {}

@staticmethod
@handle_exceptions(default_response={})
async def get_managed_queues_stats(supervisor_profile: SupervisorProfile) -> Dict[str, Any]:
    """Get statistics for managed queues"""
    try:
        managed_queues = supervisor_profile.managed_queues
        queue_stats = {}
        
        for queue_name in managed_queues:
            stats = await QueueService.get_queue_realtime_stats(queue_name)
            queue_stats[queue_name] = stats
        
        return queue_stats
        
    except Exception as e:
        logger.error(f"Error getting managed queues stats: {e}")
        return {}

@staticmethod
@handle_exceptions(default_response={})
async def get_agent_status_summary(supervisor_profile: SupervisorProfile) -> Dict[str, Any]:
    """Get summary of agent statuses"""
    try:
        managed_agents = supervisor_profile.managed_agents
        agent_statuses = {}
        
        for agent_id in managed_agents:
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            status = cache.get(cache_key, AGENT_STATUS['LOGGED_OUT'])
            
            if status not in agent_statuses:
                agent_statuses[status] = []
            
            # Get agent details
            try:
                agent_profile = await AgentProfile.objects.aget(agent_id=agent_id)
                agent_info = {
                    'agent_id': agent_id,
                    'name': agent_profile.full_name,
                    'status': status,
                    'current_queue': await SupervisorService._get_agent_current_queue(agent_id),
                    'current_call': await SupervisorService._get_agent_current_call(agent_id)
                }
                agent_statuses[status].append(agent_info)
            except AgentProfile.DoesNotExist:
                # Use basic agent info
                agent_info = {
                    'agent_id': agent_id,
                    'name': agent_id,
                    'status': status,
                    'current_queue': None,
                    'current_call': None
                }
                agent_statuses[status].append(agent_info)
        
        return agent_statuses
        
    except Exception as e:
        logger.error(f"Error getting agent status summary: {e}")
        return {}

@staticmethod
async def _get_agent_current_queue(agent_id: str) -> Optional[str]:
    """Get agent's current queue"""
    try:
        agent = await QueueAgent.objects.aget(agent_id=agent_id)
        return agent.current_queue.name if agent.current_queue else None
    except QueueAgent.DoesNotExist:
        return None

@staticmethod
async def _get_agent_current_call(agent_id: str) -> Optional[Dict[str, Any]]:
    """Get agent's current call information"""
    try:
        agent = await QueueAgent.objects.aget(agent_id=agent_id)
        if not agent.current_call:
            return None
        
        call = agent.current_call
        return {
            'call_id': call.call_id,
            'caller_id': call.caller_id,
            'duration': call.duration,
            'queue': call.queue
        }
    except QueueAgent.DoesNotExist:
        return None

@staticmethod
@handle_exceptions(default_response=[])
async def get_active_alerts(supervisor_profile: SupervisorProfile, limit: int = 10) -> List[Dict[str, Any]]:
    """Get active alerts for supervisor"""
    try:
        alerts = await SupervisorAlert.objects.filter(
            supervisor=supervisor_profile,
            status='active'
        ).order_by('-triggered_at').values(
            'id', 'alert_type', 'priority', 'title', 'message',
            'triggered_at', 'affected_queues', 'affected_agents'
        )[:limit]
        
        return list(alerts)
        
    except Exception as e:
        logger.error(f"Error getting active alerts: {e}")
        return []

@staticmethod
@handle_exceptions(default_response=[])
async def get_recent_team_calls(supervisor_profile: SupervisorProfile, limit: int = 10) -> List[Dict[str, Any]]:
    """Get recent calls for supervisor's team"""
    try:
        managed_queues = supervisor_profile.managed_queues
        
        calls = await CallSession.objects.filter(
            queue__in=managed_queues
        ).order_by('-start_time').values(
            'call_id', 'caller_id', 'caller_name', 'queue', 'agent',
            'start_time', 'end_time', 'duration', 'status', 'wait_time'
        )[:limit]
        
        calls_list = []
        for call in calls:
            call_data = dict(call)
            call_data['formatted_duration'] = OptimaxUtils.format_duration(call['duration'])
            call_data['formatted_wait_time'] = OptimaxUtils.format_duration(call['wait_time'])
            calls_list.append(call_data)
        
        return calls_list
        
    except Exception as e:
        logger.error(f"Error getting recent team calls: {e}")
        return []

@staticmethod
@handle_exceptions(default_response={})
async def get_performance_metrics(supervisor_profile: SupervisorProfile) -> Dict[str, Any]:
    """Get performance metrics for supervisor's team"""
    try:
        managed_agents = supervisor_profile.managed_agents
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        # Get performance data for the past week
        performance_data = await AgentPerformance.objects.filter(
            agent__agent_id__in=managed_agents,
            date__gte=week_ago
        ).values('date').annotate(
            total_calls=Sum('total_calls'),
            answered_calls=Sum('answered_calls'),
            total_talk_time=Sum('total_talk_time'),
            avg_handle_time=Avg('average_handle_time')
        ).order_by('date')
        
        # Calculate trends
        calls_trend = []
        answer_rate_trend = []
        handle_time_trend = []
        
        for day_data in performance_data:
            date_str = day_data['date'].isoformat()
            total_calls = day_data['total_calls'] or 0
            answered_calls = day_data['answered_calls'] or 0
            total_talk_time = day_data['total_talk_time'] or 0
            avg_handle_time = day_data['avg_handle_time'] or 0
            
            answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
            
            calls_trend.append({'date': date_str, 'value': total_calls})
            answer_rate_trend.append({'date': date_str, 'value': round(answer_rate, 2)})
            handle_time_trend.append({'date': date_str, 'value': int(avg_handle_time)})
        
        return {
            'calls_trend': calls_trend,
            'answer_rate_trend': answer_rate_trend,
            'handle_time_trend': handle_time_trend
        }
        
    except Exception as e:
        logger.error(f"Error getting performance metrics: {e}")
        return {}
class TeamManagementService:
"""
Service for team management operations
"""

@staticmethod
@handle_exceptions(default_response=[])
async def get_supervisor_teams(supervisor_profile: SupervisorProfile) -> List[Dict[str, Any]]:
    """Get teams managed by supervisor"""
    try:
        teams = await SupervisorTeam.objects.filter(
            supervisor=supervisor_profile,
            is_active=True
        ).values(
            'id', 'name', 'description', 'department', 'location',
            'agent_count', 'queue_count'
        )
        
        teams_list = []
        for team in teams:
            team_data = dict(team)
            
            # Get team performance
            performance = await TeamManagementService.get_team_performance(team['id'])
            team_data['performance'] = performance
            
            teams_list.append(team_data)
        
        return teams_list
        
    except Exception as e:
        logger.error(f"Error getting supervisor teams: {e}")
        return []

@staticmethod
@handle_exceptions(default_response={})
async def get_team_performance(team_id: str) -> Dict[str, Any]:
    """Get performance metrics for a team"""
    try:
        team = await SupervisorTeam.objects.aget(id=team_id)
        agent_ids = team.agents
        
        # Get today's performance for team agents
        today = timezone.now().date()
        
        today_performance = await AgentPerformance.objects.filter(
            agent__agent_id__in=agent_ids,
            date=today
        ).aggregate(
            total_calls=Sum('total_calls'),
            answered_calls=Sum('answered_calls'),
            total_talk_time=Sum('total_talk_time'),
            avg_quality_score=Avg('quality_score')
        )
        
        total_calls = today_performance['total_calls'] or 0
        answered_calls = today_performance['answered_calls'] or 0
        total_talk_time = today_performance['total_talk_time'] or 0
        avg_quality_score = today_performance['avg_quality_score'] or 0
        
        answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
        avg_handle_time = (total_talk_time / answered_calls) if answered_calls > 0 else 0
        
        return {
            'total_calls': total_calls,
            'answered_calls': answered_calls,
            'answer_rate': round(answer_rate, 2),
            'average_handle_time': int(avg_handle_time),
            'quality_score': round(avg_quality_score, 2),
            'service_level': await TeamManagementService._calculate_service_level(team),
            'adherence': await TeamManagementService._calculate_team_adherence(agent_ids)
        }
        
    except Exception as e:
        logger.error(f"Error getting team performance: {e}")
        return {}

@staticmethod
async def _calculate_service_level(team: SupervisorTeam) -> float:
    """Calculate team service level (simplified)"""
    try:
        # This would typically calculate based on calls answered within target time
        # For now, return a mock value
        return 85.5
    except Exception:
        return 0.0

@staticmethod
async def _calculate_team_adherence(agent_ids: List[str]) -> float:
    """Calculate team schedule adherence (simplified)"""
    try:
        # This would typically calculate based on agent schedule adherence
        # For now, return a mock value
        return 92.0
    except Exception:
        return 0.0

@staticmethod
@handle_exceptions(default_response=False)
async def add_agent_to_team(team_id: str, agent_id: str, supervisor_profile: SupervisorProfile) -> bool:
    """Add agent to team"""
    try:
        team = await SupervisorTeam.objects.aget(id=team_id, supervisor=supervisor_profile)
        
        # Verify agent exists
        try:
            agent_profile = await AgentProfile.objects.aget(agent_id=agent_id)
        except AgentProfile.DoesNotExist:
            logger.error(f"Agent not found: {agent_id}")
            return False
        
        team.add_agent(agent_id)
        
        # Update supervisor's managed agents if not already included
        if agent_id not in supervisor_profile.managed_agents:
            supervisor_profile.managed_agents.append(agent_id)
            await supervisor_profile.asave()
        
        # Log the action
        await TeamManagementService._log_team_action(
            supervisor_profile,
            'add_agent_to_team',
            f"Added agent {agent_id} to team {team.name}",
            {'team_id': str(team_id), 'agent_id': agent_id}
        )
        
        return True
        
    except SupervisorTeam.DoesNotExist:
        logger.error(f"Team not found or access denied: {team_id}")
        return False
    except Exception as e:
        logger.error(f"Error adding agent to team: {e}")
        return False

@staticmethod
@handle_exceptions(default_response=False)
async def remove_agent_from_team(team_id: str, agent_id: str, supervisor_profile: SupervisorProfile) -> bool:
    """Remove agent from team"""
    try:
        team = await SupervisorTeam.objects.aget(id=team_id, supervisor=supervisor_profile)
        team.remove_agent(agent_id)
        
        # Log the action
        await TeamManagementService._log_team_action(
            supervisor_profile,
            'remove_agent_from_team',
            f"Removed agent {agent_id} from team {team.name}",
            {'team_id': str(team_id), 'agent_id': agent_id}
        )
        
        return True
        
    except SupervisorTeam.DoesNotExist:
        logger.error(f"Team not found or access denied: {team_id}")
        return False
    except Exception as e:
        logger.error(f"Error removing agent from team: {e}")
        return False

@staticmethod
async def _log_team_action(supervisor_profile: SupervisorProfile, action_type: str, description: str, parameters: Dict[str, Any]):
    """Log team management action"""
    try:
        from .models import SupervisorActionLog
        
        await SupervisorActionLog.objects.acreate(
            supervisor=supervisor_profile,
            action_type='team_management',
            action_name=action_type,
            description=description,
            parameters=parameters,
            performed_at=timezone.now()
        )
        
    except Exception as e:
        logger.error(f"Error logging team action: {e}")
class CallMonitoringService:
"""
Service for call monitoring operations
"""

@staticmethod
@handle_exceptions(default_response=False)
async def start_monitoring(supervisor_profile: SupervisorProfile, agent_id: str, 
                         call_id: str, monitoring_type: str = 'silent') -> bool:
    """Start monitoring a call"""
    try:
        # Verify agent and call exist
        try:
            agent_profile = await AgentProfile.objects.aget(agent_id=agent_id)
            call_session = await CallSession.objects.aget(call_id=call_id)
        except (AgentProfile.DoesNotExist, CallSession.DoesNotExist):
            logger.error(f"Agent or call not found: agent={agent_id}, call={call_id}")
            return False
        
        # Check if supervisor can monitor this agent
        if agent_id not in supervisor_profile.managed_agents:
            logger.error(f"Supervisor not authorized to monitor agent: {agent_id}")
            return False
        
        # Create monitoring session
        monitoring_session = await CallMonitoringSession.objects.acreate(
            supervisor=supervisor_profile,
            agent=agent_profile,
            call=call_session,
            monitoring_type=monitoring_type,
            start_time=timezone.now()
        )
        
        # Execute AMI action based on monitoring type
        if monitoring_type == 'whisper':
            success = await CallMonitoringService._start_whisper_monitoring(call_id, supervisor_profile.extension)
        elif monitoring_type == 'barge':
            success = await CallMonitoringService._start_barge_monitoring(call_id, supervisor_profile.extension)
        else:  # silent monitoring
            success = True
        
        if success:
            # Notify agent about monitoring (if required)
            if monitoring_type != 'silent':
                await CallMonitoringService._notify_agent_monitoring(agent_id, monitoring_type, supervisor_profile.full_name)
            
            # Log the action
            await CallMonitoringService._log_monitoring_action(
                supervisor_profile,
                f"Started {monitoring_type} monitoring on call {call_id}",
                {'agent_id': agent_id, 'call_id': call_id, 'monitoring_type': monitoring_type}
            )
            
            return True
        else:
            # Delete the monitoring session if AMI action failed
            await monitoring_session.adelete()
            return False
        
    except Exception as e:
        logger.error(f"Error starting call monitoring: {e}")
        return False

@staticmethod
async def _start_whisper_monitoring(call_id: str, supervisor_extension: str) -> bool:
    """Start whisper monitoring via AMI"""
    try:
        # This would use AMI to start whisper monitoring
        # For now, return mock success
        return True
    except Exception as e:
        logger.error(f"Error starting whisper monitoring: {e}")
        return False

@staticmethod
async def _start_barge_monitoring(call_id: str, supervisor_extension: str) -> bool:
    """Start barge monitoring via AMI"""
    try:
        # This would use AMI to start barge monitoring
        # For now, return mock success
        return True
    except Exception as e:
        logger.error(f"Error starting barge monitoring: {e}")
        return False

@staticmethod
async def _notify_agent_monitoring(agent_id: str, monitoring_type: str, supervisor_name: str):
    """Notify agent about monitoring"""
    try:
        # Send notification to agent
        agent_profile = await AgentProfile.objects.aget(agent_id=agent_id)
        
        message = f"Supervisor {supervisor_name} is {monitoring_type} monitoring your call"
        
        await NotificationService.create_and_send_notifications(
            'agent_monitoring',
            [agent_profile.user],
            [],
            [],
            {
                'monitoring_type': monitoring_type,
                'supervisor_name': supervisor_name,
                'message': message,
                'timestamp': timezone.now().isoformat()
            }
        )
        
    except Exception as e:
        logger.error(f"Error notifying agent about monitoring: {e}")

@staticmethod
@handle_exceptions(default_response=False)
async def end_monitoring(monitoring_session_id: str, supervisor_profile: SupervisorProfile) -> bool:
    """End call monitoring session"""
    try:
        monitoring_session = await CallMonitoringSession.objects.aget(
            id=monitoring_session_id,
            supervisor=supervisor_profile
        )
        
        monitoring_session.end_session()
        
        # Execute AMI action to stop monitoring
        await CallMonitoringService._stop_monitoring(monitoring_session.call.call_id)
        
        # Log the action
        await CallMonitoringService._log_monitoring_action(
            supervisor_profile,
            f"Ended monitoring session for call {monitoring_session.call.call_id}",
            {'monitoring_session_id': str(monitoring_session_id)}
        )
        
        return True
        
    except CallMonitoringSession.DoesNotExist:
        logger.error(f"Monitoring session not found: {monitoring_session_id}")
        return False
    except Exception as e:
        logger.error(f"Error ending call monitoring: {e}")
        return False

@staticmethod
async def _stop_monitoring(call_id: str):
    """Stop monitoring via AMI"""
    try:
        # This would use AMI to stop monitoring
        # For now, just log
        logger.debug(f"Stopped monitoring for call: {call_id}")
    except Exception as e:
        logger.error(f"Error stopping monitoring: {e}")

@staticmethod
@handle_exceptions(default_response=[])
async def get_active_monitoring_sessions(supervisor_profile: SupervisorProfile) -> List[Dict[str, Any]]:
    """Get active monitoring sessions for supervisor"""
    try:
        sessions = await CallMonitoringSession.objects.filter(
            supervisor=supervisor_profile,
            is_completed=False
        ).select_related('agent', 'call').values(
            'id', 'monitoring_type', 'start_time', 'duration',
            'agent__agent_id', 'agent__user__first_name', 'agent__user__last_name',
            'call__call_id', 'call__caller_id', 'call__queue'
        )
        
        sessions_list = []
        for session in sessions:
            session_data = dict(session)
            session_data['agent_name'] = f"{session['agent__user__first_name']} {session['agent__user__last_name']}"
            session_data['caller_id'] = session['call__caller_id']
            session_data['queue'] = session['call__queue']
            sessions_list.append(session_data)
        
        return sessions_list
        
    except Exception as e:
        logger.error(f"Error getting active monitoring sessions: {e}")
        return []

@staticmethod
async def _log_monitoring_action(supervisor_profile: SupervisorProfile, description: str, parameters: Dict[str, Any]):
    """Log monitoring action"""
    try:
        from .models import SupervisorActionLog
        
        await SupervisorActionLog.objects.acreate(
            supervisor=supervisor_profile,
            action_type='call_monitoring',
            action_name='call_monitoring',
            description=description,
            parameters=parameters,
            performed_at=timezone.now()
        )
        
    except Exception as e:
        logger.error(f"Error logging monitoring action: {e}")
class AlertManagementService:
"""
Service for alert management operations
"""

@staticmethod
@handle_exceptions(default_response=False)
async def create_alert(supervisor_profile: SupervisorProfile, alert_data: Dict[str, Any]) -> bool:
    """Create a new alert"""
    try:
        alert = await SupervisorAlert.objects.acreate(
            supervisor=supervisor_profile,
            alert_type=alert_data.get('alert_type', 'custom'),
            priority=alert_data.get('priority', 'medium'),
            title=alert_data.get('title', ''),
            message=alert_data.get('message', ''),
            trigger_value=alert_data.get('trigger_value'),
            threshold_value=alert_data.get('threshold_value'),
            affected_queues=alert_data.get('affected_queues', []),
            affected_agents=alert_data.get('affected_agents', []),
            related_entity_id=alert_data.get('related_entity_id'),
            triggered_at=timezone.now()
        )
        
        # Send real-time notification
        await RealTimeService.broadcast_supervisor_alert(alert)
        
        return True
        
    except Exception as e:
        logger.error(f"Error creating alert: {e}")
        return False

@staticmethod
@handle_exceptions(default_response=False)
async def acknowledge_alert(alert_id: str, supervisor_profile: SupervisorProfile) -> bool:
    """Acknowledge an alert"""
    try:
        alert = await SupervisorAlert.objects.aget(id=alert_id, supervisor=supervisor_profile)
        alert.acknowledge(supervisor_profile.user)
        return True
        
    except SupervisorAlert.DoesNotExist:
        logger.error(f"Alert not found: {alert_id}")
        return False
    except Exception as e:
        logger.error(f"Error acknowledging alert: {e}")
        return False

@staticmethod
@handle_exceptions(default_response=False)
async def resolve_alert(alert_id: str, supervisor_profile: SupervisorProfile, 
                      notes: str = None, action: str = None) -> bool:
    """Resolve an alert"""
    try:
        alert = await SupervisorAlert.objects.aget(id=alert_id, supervisor=supervisor_profile)
        alert.resolve(notes, action)
        return True
        
    except SupervisorAlert.DoesNotExist:
        logger.error(f"Alert not found: {alert_id}")
        return False
    except Exception as e:
        logger.error(f"Error resolving alert: {e}")
        return False