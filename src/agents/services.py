"""
Service layer for agent portal operations
"""
import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.cache import cache

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import handle_exceptions, cache_result
from shared.constants import AGENT_STATUS, CALL_STATUS, CACHE_KEYS

from .models import AgentProfile, AgentSession, AgentBreak, AgentQueueAssignment, AgentPerformance, AgentNote, AgentGoal
from queue_processor.models import Queue, CallSession, Agent as QueueAgent
from queue_processor.services import QueueService, AgentService as QueueAgentService, CallService as QueueCallService
from ami_client.services import AMIActionService
from realtime.services import RealTimeService, NotificationService

logger = logging.getLogger(__name__)


class AgentService:
    """
    Service for agent-related operations
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def get_agent_profile(user: User) -> Optional[AgentProfile]:
        """Get agent profile for user"""
        try:
            return await AgentProfile.objects.select_related('user').aget(user=user)
        except AgentProfile.DoesNotExist:
            logger.warning(f"Agent profile not found for user: {user.username}")
            return None
        except Exception as e:
            logger.error(f"Error getting agent profile: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def get_agent_by_id(agent_id: str) -> Optional[AgentProfile]:
        """Get agent profile by agent ID"""
        try:
            return await AgentProfile.objects.select_related('user').aget(agent_id=agent_id)
        except AgentProfile.DoesNotExist:
            logger.warning(f"Agent profile not found: {agent_id}")
            return None
        except Exception as e:
            logger.error(f"Error getting agent by ID: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_dashboard_data(agent_profile: AgentProfile) -> Dict[str, Any]:
        """Get comprehensive dashboard data for agent"""
        with PerformanceTimer(f"Get dashboard data for {agent_profile.agent_id}"):
            try:
                agent_id = agent_profile.agent_id
                
                # Get current status
                current_status = await StatusService.get_agent_status(agent_id)
                
                # Get current call
                current_call = await CallService.get_current_call(agent_id)
                
                # Get queue statistics
                queue_stats = await AgentService.get_agent_queue_statistics(agent_profile)
                
                # Get performance metrics for today
                today_performance = await AgentService.get_today_performance(agent_profile)
                
                # Get recent calls
                recent_calls = await CallService.get_recent_calls(agent_id, limit=5)
                
                # Get notifications
                notifications = await NotificationService.get_user_notifications(
                    agent_profile.user, 
                    unread_only=True, 
                    limit=5
                )
                
                # Get goals progress
                goals = await AgentService.get_active_goals(agent_profile)
                
                dashboard_data = {
                    'agent': {
                        'id': agent_profile.agent_id,
                        'name': agent_profile.full_name,
                        'role': agent_profile.role,
                        'team': agent_profile.team,
                        'profile_picture': agent_profile.profile_picture.url if agent_profile.profile_picture else None
                    },
                    'status': current_status,
                    'current_call': current_call,
                    'queue_statistics': queue_stats,
                    'today_performance': today_performance,
                    'recent_calls': recent_calls,
                    'notifications': notifications,
                    'goals': goals,
                    'timestamp': timezone.now().isoformat()
                }
                
                return dashboard_data
                
            except Exception as e:
                logger.error(f"Error getting dashboard data: {e}")
                return {}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_agent_queues(agent_profile: AgentProfile) -> List[Dict[str, Any]]:
        """Get agent's assigned queues with statistics"""
        try:
            assignments = await AgentQueueAssignment.objects.filter(
                agent=agent_profile,
                is_active=True
            ).select_related('queue').values()
            
            queues_data = []
            
            for assignment in assignments:
                queue_name = assignment['queue_id']
                
                # Get queue statistics
                queue_stats = await QueueService.get_queue_realtime_stats(queue_name)
                
                # Get agent-specific queue statistics
                agent_queue_stats = await AgentService.get_agent_queue_performance(
                    agent_profile.agent_id,
                    queue_name
                )
                
                queue_data = {
                    'queue_name': queue_name,
                    'is_paused': assignment['is_paused'],
                    'pause_reason': assignment['pause_reason'],
                    'penalty': assignment['penalty'],
                    'max_calls': assignment['max_calls'],
                    'queue_statistics': queue_stats,
                    'agent_performance': agent_queue_stats
                }
                
                queues_data.append(queue_data)
            
            return queues_data
            
        except Exception as e:
            logger.error(f"Error getting agent queues: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def manage_queue_assignment(agent_profile: AgentProfile, queue_name: str, 
                                    action: str, reason: str = '') -> bool:
        """Pause or resume queue assignment for agent"""
        try:
            assignment = await AgentQueueAssignment.objects.select_related('queue').aget(
                agent=agent_profile,
                queue__name=queue_name,
                is_active=True
            )
            
            if action == 'pause':
                assignment.pause_assignment(reason)
                
                # Update agent status in Asterisk via AMI
                await AMIActionService.execute_action(
                    'default',  # Assuming default AMI connection
                    'Pause',
                    {
                        'Queue': queue_name,
                        'Interface': f"Agent/{agent_profile.agent_id}",
                        'Reason': reason
                    }
                )
                
            elif action == 'resume':
                assignment.resume_assignment()
                
                # Update agent status in Asterisk via AMI
                await AMIActionService.execute_action(
                    'default',
                    'Unpause',
                    {
                        'Queue': queue_name,
                        'Interface': f"Agent/{agent_profile.agent_id}"
                    }
                )
            
            else:
                logger.error(f"Invalid queue action: {action}")
                return False
            
            # Broadcast status update
            await RealTimeService.broadcast_agent_status_update(
                agent_profile.agent_id,
                {
                    'queue': queue_name,
                    'action': action,
                    'reason': reason,
                    'timestamp': timezone.now().isoformat()
                }
            )
            
            return True
            
        except AgentQueueAssignment.DoesNotExist:
            logger.warning(f"Queue assignment not found: {agent_profile.agent_id} -> {queue_name}")
            return False
        except Exception as e:
            logger.error(f"Error managing queue assignment: {e}")
            return False
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_queue_statistics(agent_profile: AgentProfile) -> Dict[str, Any]:
        """Get statistics for all agent's queues"""
        try:
            assignments = await AgentQueueAssignment.objects.filter(
                agent=agent_profile,
                is_active=True
            ).select_related('queue').values()
            
            total_calls = 0
            total_talk_time = 0
            active_queues = 0
            paused_queues = 0
            
            for assignment in assignments:
                total_calls += assignment['calls_handled']
                total_talk_time += assignment['total_talk_time']
                
                if assignment['is_paused']:
                    paused_queues += 1
                else:
                    active_queues += 1
            
            return {
                'total_queues': len(assignments),
                'active_queues': active_queues,
                'paused_queues': paused_queues,
                'total_calls_handled': total_calls,
                'total_talk_time': total_talk_time,
                'average_handle_time': total_talk_time / total_calls if total_calls > 0 else 0
            }
            
        except Exception as e:
            logger.error(f"Error getting agent queue statistics: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_queue_performance(agent_id: str, queue_name: str) -> Dict[str, Any]:
        """Get agent's performance for specific queue"""
        try:
            # This would typically query call data for the agent in this queue
            # For now, return mock data
            return {
                'calls_handled': 25,
                'average_handle_time': 180,
                'first_call_resolution': 85.5,
                'customer_satisfaction': 92.0
            }
        except Exception as e:
            logger.error(f"Error getting agent queue performance: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_today_performance(agent_profile: AgentProfile) -> Dict[str, Any]:
        """Get today's performance metrics for agent"""
        try:
            today = timezone.now().date()
            
            # Try to get existing performance record
            try:
                performance = await AgentPerformance.objects.aget(
                    agent=agent_profile,
                    date=today
                )
                
                return {
                    'calls_handled': performance.answered_calls,
                    'talk_time': performance.total_talk_time,
                    'average_handle_time': performance.average_handle_time,
                    'first_call_resolution': performance.first_call_resolution,
                    'customer_satisfaction': performance.customer_satisfaction,
                    'login_time': performance.login_time,
                    'utilization_rate': performance.utilization_rate
                }
                
            except AgentPerformance.DoesNotExist:
                # Calculate from today's calls
                today_start = timezone.make_aware(datetime.combine(today, datetime.min.time()))
                today_end = timezone.make_aware(datetime.combine(today, datetime.max.time()))
                
                today_calls = await CallSession.objects.filter(
                    agent=agent_profile.agent_id,
                    start_time__range=(today_start, today_end),
                    status=CALL_STATUS['COMPLETED']
                ).values()
                
                answered_calls = len(today_calls)
                total_talk_time = sum(call['duration'] for call in today_calls)
                avg_handle_time = total_talk_time / answered_calls if answered_calls > 0 else 0
                
                return {
                    'calls_handled': answered_calls,
                    'talk_time': total_talk_time,
                    'average_handle_time': avg_handle_time,
                    'first_call_resolution': 0.0,  # Would need call data
                    'customer_satisfaction': 0.0,  # Would need survey data
                    'login_time': 0,  # Would need session data
                    'utilization_rate': 0.0  # Would need schedule data
                }
                
        except Exception as e:
            logger.error(f"Error getting today performance: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_active_goals(agent_profile: AgentProfile) -> List[Dict[str, Any]]:
        """Get active goals for agent"""
        try:
            goals = await AgentGoal.objects.filter(
                agent=agent_profile,
                is_active=True
            ).values()
            
            goals_list = []
            for goal in goals:
                goal_data = dict(goal)
                goal_data['is_expired'] = timezone.now().date() > goal['end_date']
                goals_list.append(goal_data)
            
            return goals_list
            
        except Exception as e:
            logger.error(f"Error getting active goals: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_agent_notes(agent_profile: AgentProfile, include_private: bool = True) -> List[Dict[str, Any]]:
        """Get agent notes"""
        try:
            query = AgentNote.objects.filter(agent=agent_profile, is_archived=False)
            
            if not include_private:
                query = query.filter(is_private=False)
            
            notes = await query.select_related('author').order_by('-created_at').values(
                'id', 'note_type', 'priority', 'title', 'content', 'is_private',
                'requires_follow_up', 'follow_up_date', 'created_at',
                'author__username', 'author__first_name', 'author__last_name'
            )[:50]
            
            return list(notes)
            
        except Exception as e:
            logger.error(f"Error getting agent notes: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def create_agent_note(agent_profile: AgentProfile, author: User, title: str, 
                              content: str, note_type: str = 'general', is_private: bool = True) -> Optional[AgentNote]:
        """Create agent note"""
        try:
            note = await AgentNote.objects.acreate(
                agent=agent_profile,
                author=author,
                note_type=note_type,
                title=title,
                content=content,
                is_private=is_private,
                created_at=timezone.now()
            )
            
            return note
            
        except Exception as e:
            logger.error(f"Error creating agent note: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_settings(agent_profile: AgentProfile) -> Dict[str, Any]:
        """Get agent settings"""
        try:
            return {
                'wrap_up_time': agent_profile.wrap_up_time,
                'auto_answer': agent_profile.auto_answer,
                'recording_consent': agent_profile.recording_consent,
                'max_concurrent_calls': agent_profile.max_concurrent_calls,
                'preferred_queues': agent_profile.preferred_queues,
                'work_schedule': agent_profile.work_schedule,
                'timezone': agent_profile.timezone,
                'skills': agent_profile.skills,
                'languages': agent_profile.languages
            }
            
        except Exception as e:
            logger.error(f"Error getting agent settings: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def update_agent_settings(agent_profile: AgentProfile, settings_data: Dict[str, Any]) -> bool:
        """Update agent settings"""
        try:
            updatable_fields = [
                'wrap_up_time', 'auto_answer', 'recording_consent', 'max_concurrent_calls',
                'preferred_queues', 'work_schedule', 'timezone', 'skills', 'languages'
            ]
            
            for field in updatable_fields:
                if field in settings_data:
                    setattr(agent_profile, field, settings_data[field])
            
            await agent_profile.asave()
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating agent settings: {e}")
            return False


class StatusService:
    """
    Service for agent status management
    """
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_status(agent_id: str) -> Dict[str, Any]:
        """Get current agent status"""
        try:
            # Try to get from queue processor agent model
            try:
                agent = await QueueAgent.objects.aget(agent_id=agent_id)
                
                return {
                    'status': agent.status,
                    'current_queue': agent.current_queue.name if agent.current_queue else None,
                    'current_call': agent.current_call.call_id if agent.current_call else None,
                    'last_status_change': agent.updated_at.isoformat() if agent.updated_at else None
                }
                
            except QueueAgent.DoesNotExist:
                # Fallback to cache or default status
                cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
                cached_status = cache.get(cache_key)
                
                return {
                    'status': cached_status or AGENT_STATUS['LOGGED_OUT'],
                    'current_queue': None,
                    'current_call': None,
                    'last_status_change': None
                }
                
        except Exception as e:
            logger.error(f"Error getting agent status: {e}")
            return {'status': AGENT_STATUS['LOGGED_OUT'], 'current_queue': None, 'current_call': None}
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def update_agent_status(agent_id: str, new_status: str, reason: str = '', 
                                queue_name: str = None) -> bool:
        """Update agent status"""
        with PerformanceTimer(f"Update agent status: {agent_id} -> {new_status}"):
            try:
                # Update in queue processor
                success = await QueueAgentService.update_agent_status(agent_id, new_status, queue_name)
                
                if success:
                    # Update cache
                    cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
                    cache.set(cache_key, new_status, 300)  # Cache for 5 minutes
                    
                    # Broadcast status update
                    await RealTimeService.broadcast_agent_status_update(
                        agent_id,
                        {
                            'old_status': await StatusService._get_previous_status(agent_id),
                            'new_status': new_status,
                            'reason': reason,
                            'queue': queue_name,
                            'timestamp': timezone.now().isoformat()
                        }
                    )
                    
                    # Create status change notification for supervisors
                    await StatusService._notify_status_change(agent_id, new_status, reason)
                    
                    logger.info(f"Agent status updated: {agent_id} -> {new_status} (Reason: {reason})")
                
                return success
                
            except Exception as e:
                logger.error(f"Error updating agent status: {e}")
                return False
    
    @staticmethod
    async def _get_previous_status(agent_id: str) -> str:
        """Get previous agent status"""
        try:
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            return cache.get(cache_key, AGENT_STATUS['LOGGED_OUT'])
        except Exception:
            return AGENT_STATUS['LOGGED_OUT']
    
    @staticmethod
    async def _notify_status_change(agent_id: str, new_status: str, reason: str):
        """Notify supervisors about agent status change"""
        try:
            # Get agent profile
            agent_profile = await AgentService.get_agent_by_id(agent_id)
            if not agent_profile:
                return
            
            # Create notification for supervisors
            notification_data = {
                'type': 'agent_status_change',
                'agent_id': agent_id,
                'agent_name': agent_profile.full_name,
                'new_status': new_status,
                'reason': reason,
                'timestamp': timezone.now().isoformat()
            }
            
            # This would send to supervisors monitoring this agent
            # Implementation depends on your notification system
            
        except Exception as e:
            logger.error(f"Error notifying status change: {e}")


class CallService:
    """
    Service for agent call management
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def get_current_call(agent_id: str) -> Optional[Dict[str, Any]]:
        """Get agent's current call"""
        try:
            # Try to get from queue processor
            try:
                agent = await QueueAgent.objects.aget(agent_id=agent_id)
                
                if not agent.current_call:
                    return None
                
                call_session = agent.current_call
                
                return {
                    'call_id': call_session.call_id,
                    'caller_id': call_session.caller_id,
                    'caller_name': call_session.caller_name,
                    'queue': call_session.queue,
                    'start_time': call_session.start_time.isoformat(),
                    'duration': call_session.duration,
                    'status': call_session.status
                }
                
            except QueueAgent.DoesNotExist:
                return None
                
        except Exception as e:
            logger.error(f"Error getting current call: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_recent_calls(agent_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get agent's recent calls"""
        try:
            calls = await CallSession.objects.filter(
                agent=agent_id
            ).order_by('-start_time').values(
                'call_id', 'caller_id', 'caller_name', 'queue', 'start_time',
                'end_time', 'duration', 'status', 'wait_time'
            )[:limit]
            
            calls_list = []
            for call in calls:
                call_data = dict(call)
                call_data['formatted_duration'] = OptimaxUtils.format_duration(call['duration'])
                call_data['formatted_wait_time'] = OptimaxUtils.format_duration(call['wait_time'])
                calls_list.append(call_data)
            
            return calls_list
            
        except Exception as e:
            logger.error(f"Error getting recent calls: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def perform_call_action(agent_id: str, call_id: str, action: str, 
                                parameters: Dict[str, Any] = None) -> bool:
        """Perform call action (answer, hangup, transfer, etc.)"""
        try:
            parameters = parameters or {}
            
            # Map action to AMI action
            action_mapping = {
                'answer': 'Redirect',
                'hangup': 'Hangup',
                'transfer': 'Redirect',
                'hold': 'Pause',
                'unhold': 'Unpause',
                'mute': 'Mute',
                'unmute': 'Unmute',
                'conference': 'ConfBridge'
            }
            
            ami_action = action_mapping.get(action)
            if not ami_action:
                logger.error(f"Unsupported call action: {action}")
                return False
            
            # Get call channel information
            channel_info = await CallService._get_call_channel(call_id)
            if not channel_info:
                logger.error(f"Call channel not found: {call_id}")
                return False
            
            # Prepare AMI parameters
            ami_parameters = {
                'Channel': channel_info['channel_name']
            }
            
            # Add action-specific parameters
            if action == 'transfer':
                ami_parameters.update({
                    'Exten': parameters.get('extension', ''),
                    'Context': parameters.get('context', 'default'),
                    'Priority': 1
                })
            elif action == 'conference':
                ami_parameters.update({
                    'Conference': parameters.get('conference_name', 'default'),
                    'Profile': parameters.get('profile', 'default')
                })
            
            # Execute AMI action
            result = await AMIActionService.execute_action(
                'default',
                ami_action,
                ami_parameters
            )
            
            if result and result.status == 'success':
                # Broadcast call action event
                await RealTimeService.broadcast_call_action(
                    agent_id,
                    call_id,
                    action,
                    parameters
                )
                
                return True
            else:
                logger.error(f"AMI action failed: {ami_action} for call {call_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error performing call action: {e}")
            return False
    
    @staticmethod
    async def _get_call_channel(call_id: str) -> Optional[Dict[str, Any]]:
        """Get call channel information from AMI"""
        try:
            # This would typically query AMI channel data
            # For now, return mock data
            from ami_client.models import AMIChannel
            
            try:
                channel = await AMIChannel.objects.aget(unique_id=call_id)
                return {
                    'channel_name': channel.channel_name,
                    'unique_id': channel.unique_id,
                    'state': channel.state
                }
            except AMIChannel.DoesNotExist:
                return None
                
        except Exception as e:
            logger.error(f"Error getting call channel: {e}")
            return None


class BreakService:
    """
    Service for agent break management
    """
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def get_current_break(agent_profile: AgentProfile) -> Optional[Dict[str, Any]]:
        """Get agent's current break"""
        try:
            current_break = await AgentBreak.objects.filter(
                agent=agent_profile,
                status='active'
            ).afirst()
            
            if not current_break:
                return None
            
            return {
                'id': str(current_break.id),
                'break_type': current_break.break_type,
                'start_time': current_break.start_time.isoformat(),
                'scheduled_duration': current_break.scheduled_duration,
                'actual_duration': current_break.actual_duration,
                'reason': current_break.reason,
                'is_scheduled': current_break.is_scheduled,
                'is_overdue': current_break.is_overdue
            }
            
        except Exception as e:
            logger.error(f"Error getting current break: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_recent_breaks(agent_profile: AgentProfile, limit: int = 10) -> List[Dict[str, Any]]:
        """Get agent's recent breaks"""
        try:
            breaks = await AgentBreak.objects.filter(
                agent=agent_profile
            ).order_by('-start_time').values(
                'id', 'break_type', 'start_time', 'end_time', 'scheduled_duration',
                'actual_duration', 'reason', 'is_scheduled', 'status'
            )[:limit]
            
            breaks_list = []
            for break_obj in breaks:
                break_data = dict(break_obj)
                break_data['formatted_duration'] = OptimaxUtils.format_duration(break_data['actual_duration'])
                break_data['formatted_scheduled_duration'] = OptimaxUtils.format_duration(break_data['scheduled_duration'])
                breaks_list.append(break_data)
            
            return breaks_list
            
        except Exception as e:
            logger.error(f"Error getting recent breaks: {e}")
            return []
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_break_limits(agent_profile: AgentProfile) -> Dict[str, Any]:
        """Get break limits and usage for agent"""
        try:
            today = timezone.now().date()
            today_start = timezone.make_aware(datetime.combine(today, datetime.min.time()))
            
            # Get today's breaks
            today_breaks = await AgentBreak.objects.filter(
                agent=agent_profile,
                start_time__gte=today_start,
                status='completed'
            ).values()
            
            # Calculate usage
            total_break_time = sum(break_obj['actual_duration'] for break_obj in today_breaks)
            coffee_breaks = len([b for b in today_breaks if b['break_type'] == 'coffee'])
            lunch_breaks = len([b for b in today_breaks if b['break_type'] == 'lunch'])
            
            # Define limits (these would typically come from agent settings or company policy)
            limits = {
                'max_daily_break_time': 7200,  # 2 hours in seconds
                'max_coffee_breaks': 4,
                'max_lunch_breaks': 1,
                'min_break_interval': 900,  # 15 minutes in seconds
                'max_break_duration': 3600  # 1 hour in seconds
            }
            
            return {
                'limits': limits,
                'usage': {
                    'total_break_time': total_break_time,
                    'coffee_breaks_taken': coffee_breaks,
                    'lunch_breaks_taken': lunch_breaks,
                    'remaining_break_time': max(0, limits['max_daily_break_time'] - total_break_time),
                    'remaining_coffee_breaks': max(0, limits['max_coffee_breaks'] - coffee_breaks),
                    'remaining_lunch_breaks': max(0, limits['max_lunch_breaks'] - lunch_breaks)
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting break limits: {e}")
            return {'limits': {}, 'usage': {}}
    
    @staticmethod
    @handle_exceptions(default_response=(False, "Unknown error"))
    async def can_take_break(agent_profile: AgentProfile, break_type: str) -> Tuple[bool, str]:
        """Check if agent can take a break"""
        try:
            # Check if agent is already on break
            current_break = await BreakService.get_current_break(agent_profile)
            if current_break:
                return False, "Agent is already on a break"
            
            # Check if agent is on a call
            current_call = await CallService.get_current_call(agent_profile.agent_id)
            if current_call:
                return False, "Agent is currently on a call"
            
            # Check break limits
            break_limits = await BreakService.get_break_limits(agent_profile)
            usage = break_limits['usage']
            limits = break_limits['limits']
            
            if break_type == 'coffee' and usage['remaining_coffee_breaks'] <= 0:
                return False, "Maximum coffee breaks reached for today"
            
            if break_type == 'lunch' and usage['remaining_lunch_breaks'] <= 0:
                return False, "Lunch break already taken today"
            
            if usage['remaining_break_time'] <= 0:
                return False, "Maximum break time reached for today"
            
            # Check minimum interval since last break
            last_break = await AgentBreak.objects.filter(
                agent=agent_profile,
                status='completed'
            ).order_by('-end_time').afirst()
            
            if last_break:
                time_since_last_break = (timezone.now() - last_break.end_time).total_seconds()
                if time_since_last_break < limits['min_break_interval']:
                    return False, f"Minimum break interval not met. Please wait {int(limits['min_break_interval'] - time_since_last_break)} seconds"
            
            return True, "Can take break"
            
        except Exception as e:
            logger.error(f"Error checking break eligibility: {e}")
            return False, "Error checking break eligibility"
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def start_break(agent_profile: AgentProfile, break_type: str, 
                         scheduled_duration: int, reason: str = '') -> Optional[AgentBreak]:
        """Start a break for agent"""
        try:
            # Update agent status to break
            success = await StatusService.update_agent_status(
                agent_profile.agent_id,
                AGENT_STATUS['ON_BREAK'],
                f"{break_type} break: {reason}"
            )
            
            if not success:
                logger.error("Failed to update agent status for break")
                return None
            
            # Create break record
            break_session = await AgentBreak.objects.acreate(
                agent=agent_profile,
                break_type=break_type,
                start_time=timezone.now(),
                scheduled_duration=scheduled_duration,
                reason=reason
            )
            
            # Schedule break end reminder
            asyncio.create_task(BreakService._schedule_break_reminder(break_session))
            
            logger.info(f"Break started: {agent_profile.agent_id} - {break_type} - {scheduled_duration}s")
            
            return break_session
            
        except Exception as e:
            logger.error(f"Error starting break: {e}")
            return None
    
    @staticmethod
    @handle_exceptions(default_response=False)
    async def end_current_break(agent_profile: AgentProfile) -> bool:
        """End agent's current break"""
        try:
            current_break = await AgentBreak.objects.filter(
                agent=agent_profile,
                status='active'
            ).afirst()
            
            if not current_break:
                return False
            
            # End the break
            current_break.end_break()
            
            # Update agent status back to available
            await StatusService.update_agent_status(
                agent_profile.agent_id,
                AGENT_STATUS['AVAILABLE'],
                "Break ended"
            )
            
            logger.info(f"Break ended: {agent_profile.agent_id} - Duration: {current_break.actual_duration}s")
            
            return True
            
        except Exception as e:
            logger.error(f"Error ending break: {e}")
            return False
    
    @staticmethod
    async def _schedule_break_reminder(break_session: AgentBreak):
        """Schedule break end reminder"""
        try:
            # Calculate when to send reminder (5 minutes before scheduled end)
            reminder_time = break_session.scheduled_duration - 300  # 5 minutes in seconds
            
            if reminder_time > 0:
                await asyncio.sleep(reminder_time)
                
                # Check if break is still active
                current_break = await AgentBreak.objects.filter(
                    id=break_session.id,
                    status='active'
                ).afirst()
                
                if current_break:
                    # Send reminder notification
                    await NotificationService.create_and_send_notifications(
                        'break_reminder',
                        [break_session.agent.user],
                        [],
                        [],
                        {
                            'break_type': break_session.break_type,
                            'remaining_time': 300,  # 5 minutes
                            'message': f"Your {break_session.break_type} break will end in 5 minutes"
                        }
                    )
                    
        except Exception as e:
            logger.error(f"Error scheduling break reminder: {e}")