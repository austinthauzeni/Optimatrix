"""
Service layer for queue processor operations
"""
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from django.utils import timezone
from django.db.models import Count, Avg, Sum, Q
from django.core.cache import cache

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import cache_result, handle_exceptions
from shared.constants import CALL_STATUS, AGENT_STATUS, CACHE_KEYS

from .models import CallSession, Queue, Agent, QueueStats, AgentStats, QueueEvent

logger = logging.getLogger(__name__)


class QueueService:
    """
    Service for queue-related operations
    """
    
    @staticmethod
    @cache_result(timeout=60)  # Cache for 1 minute
    @handle_exceptions(default_response={})
    async def get_queue_realtime_stats(queue_name: str) -> Dict[str, Any]:
        """Get real-time statistics for a queue"""
        with PerformanceTimer(f"Get realtime stats for {queue_name}"):
            try:
                # Get active calls count
                active_calls = await CallSession.objects.filter(
                    queue=queue_name,
                    status__in=[CALL_STATUS['QUEUED'], CALL_STATUS['RINGING'], CALL_STATUS['CONNECTED']]
                ).acount()
                
                # Get available agents count
                available_agents = await Agent.objects.filter(
                    current_queue__name=queue_name,
                    status=AGENT_STATUS['AVAILABLE'],
                    is_active=True
                ).acount()
                
                # Get longest wait time
                longest_wait_call = await CallSession.objects.filter(
                    queue=queue_name,
                    status=CALL_STATUS['QUEUED']
                ).order_by('start_time').afirst()
                
                longest_wait = 0
                if longest_wait_call:
                    longest_wait = int((timezone.now() - longest_wait_call.start_time).total_seconds())
                
                return {
                    'queue': queue_name,
                    'active_calls': active_calls,
                    'available_agents': available_agents,
                    'longest_wait_seconds': longest_wait,
                    'timestamp': timezone.now().isoformat()
                }
                
            except Exception as e:
                logger.error(f"Error getting real-time queue stats: {e}")
                return {}
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_active_calls(queue_name: str = None) -> List[Dict[str, Any]]:
        """Get list of active calls"""
        query = CallSession.objects.filter(
            status__in=[CALL_STATUS['QUEUED'], CALL_STATUS['RINGING'], CALL_STATUS['CONNECTED']]
        )
        
        if queue_name:
            query = query.filter(queue=queue_name)
            
        active_calls = await query.order_by('start_time').values()
        
        calls_list = []
        for call in active_calls:
            call_data = dict(call)
            
            # Calculate current wait time for queued calls
            if call['status'] == CALL_STATUS['QUEUED']:
                wait_time = int((timezone.now() - call['start_time']).total_seconds())
                call_data['current_wait_seconds'] = wait_time
            else:
                call_data['current_wait_seconds'] = call['wait_time']
                
            calls_list.append(call_data)
            
        return calls_list
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_queue_daily_stats(queue_name: str, date: datetime = None) -> Dict[str, Any]:
        """Get daily statistics for a queue"""
        if date is None:
            date = timezone.now().date()
            
        start_of_day = timezone.make_aware(datetime.combine(date, datetime.min.time()))
        end_of_day = timezone.make_aware(datetime.combine(date, datetime.max.time()))
        
        try:
            calls = await CallSession.objects.filter(
                queue=queue_name,
                start_time__range=(start_of_day, end_of_day)
            ).values()
            
            total_calls = len(calls)
            answered_calls = len([c for c in calls if c['status'] == CALL_STATUS['COMPLETED']])
            abandoned_calls = len([c for c in calls if c['status'] == CALL_STATUS['ABANDONED']])
            
            talk_times = [c['duration'] for c in calls if c['duration'] > 0]
            wait_times = [c['wait_time'] for c in calls if c['wait_time'] > 0]
            
            total_talk_time = sum(talk_times)
            total_wait_time = sum(wait_times)
            avg_talk_time = int(total_talk_time / len(talk_times)) if talk_times else 0
            avg_wait_time = int(total_wait_time / len(wait_times)) if wait_times else 0
            
            abandonment_rate = (abandoned_calls / total_calls * 100) if total_calls > 0 else 0
            answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
            
            return {
                'date': date.isoformat(),
                'queue': queue_name,
                'total_calls': total_calls,
                'answered_calls': answered_calls,
                'abandoned_calls': abandoned_calls,
                'abandonment_rate': round(abandonment_rate, 2),
                'answer_rate': round(answer_rate, 2),
                'total_talk_time': total_talk_time,
                'total_wait_time': total_wait_time,
                'avg_talk_time': avg_talk_time,
                'avg_wait_time': avg_wait_time,
            }
            
        except Exception as e:
            logger.error(f"Error getting daily queue stats: {e}")
            return {}


class AgentService:
    """
    Service for agent-related operations
    """
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_agent_status_list() -> List[Dict[str, Any]]:
        """Get current status of all agents"""
        agents = await Agent.objects.filter(is_active=True).order_by('first_name').values()
        
        agent_list = []
        for agent in agents:
            agent_data = dict(agent)
            
            # Get current call information if any
            if agent['current_call_id']:
                try:
                    call = await CallSession.objects.aget(id=agent['current_call_id'])
                    agent_data['current_call'] = {
                        'call_id': call.call_id,
                        'caller_id': call.caller_id,
                        'duration': call.duration,
                        'queue': call.queue
                    }
                except CallSession.DoesNotExist:
                    agent_data['current_call'] = None
            
            agent_list.append(agent_data)
            
        return agent_list
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_agent_performance(agent_id: str, days: int = 30) -> Dict[str, Any]:
        """Get performance statistics for an agent"""
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=days)
        
        try:
            agent = await Agent.objects.aget(agent_id=agent_id)
            
            # Get calls in date range
            calls = await CallSession.objects.filter(
                agent=agent_id,
                start_time__date__range=(start_date, end_date)
            ).values()
            
            total_calls = len(calls)
            answered_calls = len([c for c in calls if c['status'] == CALL_STATUS['COMPLETED']])
            missed_calls = len([c for c in calls if c['status'] == CALL_STATUS['MISSED']])
            
            talk_times = [c['duration'] for c in calls if c['duration'] > 0]
            total_talk_time = sum(talk_times)
            avg_talk_time = int(total_talk_time / len(talk_times)) if talk_times else 0
            
            answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
            
            return {
                'agent_id': agent_id,
                'agent_name': agent.full_name,
                'period': f"{start_date} to {end_date}",
                'total_calls': total_calls,
                'answered_calls': answered_calls,
                'missed_calls': missed_calls,
                'answer_rate': round(answer_rate, 2),
                'total_talk_time': total_talk_time,
                'avg_talk_time': avg_talk_time,
                'avg_calls_per_day': round(total_calls / days, 1) if days > 0 else 0,
            }
            
        except Agent.DoesNotExist:
            logger.warning(f"Agent not found: {agent_id}")
            return {}
        except Exception as e:
            logger.error(f"Error getting agent performance: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=None)
    async def update_agent_status(agent_id: str, status: str, queue_name: str = None):
        """Update agent status"""
        try:
            agent = await Agent.objects.aget(agent_id=agent_id)
            agent.status = status
            
            if queue_name:
                queue = await Queue.objects.aget(name=queue_name)
                agent.current_queue = queue
                
            await agent.asave()
            
            # Update cache
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            cache.set(cache_key, status, 300)
            
            logger.info(f"Updated agent {agent_id} status to {status}")
            
        except Agent.DoesNotExist:
            logger.warning(f"Agent not found: {agent_id}")
        except Queue.DoesNotExist:
            logger.warning(f"Queue not found: {queue_name}")
        except Exception as e:
            logger.error(f"Error updating agent status: {e}")


class CallService:
    """
    Service for call-related operations
    """
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_recent_calls(limit: int = 50, queue_name: str = None) -> List[Dict[str, Any]]:
        """Get recent calls with pagination"""
        query = CallSession.objects.all().order_by('-start_time')
        
        if queue_name:
            query = query.filter(queue=queue_name)
            
        calls = await query.values()[:limit]
        
        calls_list = []
        for call in calls:
            call_data = dict(call)
            
            # Format durations
            call_data['formatted_duration'] = OptimaxUtils.format_duration(call['duration'])
            call_data['formatted_wait_time'] = OptimaxUtils.format_duration(call['wait_time'])
            
            calls_list.append(call_data)
            
        return calls_list
    
    @staticmethod
    @handle_exceptions(default_response={})
    async def get_call_details(call_id: str) -> Dict[str, Any]:
        """Get detailed information for a specific call"""
        try:
            call = await CallSession.objects.aget(call_id=call_id)
            
            # Get all events for this call
            events = await QueueEvent.objects.filter(call_id=call_id).order_by('timestamp').values()
            
            call_data = {
                'call_id': call.call_id,
                'queue': call.queue,
                'agent': call.agent,
                'caller_id': call.caller_id,
                'caller_name': call.caller_name,
                'start_time': call.start_time,
                'end_time': call.end_time,
                'duration': call.duration,
                'wait_time': call.wait_time,
                'status': call.status,
                'recording_available': call.recording_available,
                'recording_path': call.recording_path,
                'notes': call.notes,
                'events': list(events),
                'formatted_duration': call.formatted_duration,
                'formatted_wait_time': call.formatted_wait_time,
            }
            
            return call_data
            
        except CallSession.DoesNotExist:
            logger.warning(f"Call not found: {call_id}")
            return {}
        except Exception as e:
            logger.error(f"Error getting call details: {e}")
            return {}
    
    @staticmethod
    @handle_exceptions(default_response=0)
    async def get_today_call_stats() -> Dict[str, Any]:
        """Get today's call statistics"""
        today = timezone.now().date()
        start_of_day = timezone.make_aware(datetime.combine(today, datetime.min.time()))
        
        try:
            total_calls = await CallSession.objects.filter(
                start_time__gte=start_of_day
            ).acount()
            
            answered_calls = await CallSession.objects.filter(
                start_time__gte=start_of_day,
                status=CALL_STATUS['COMPLETED']
            ).acount()
            
            abandoned_calls = await CallSession.objects.filter(
                start_time__gte=start_of_day,
                status=CALL_STATUS['ABANDONED']
            ).acount()
            
            active_calls = await CallSession.objects.filter(
                status__in=[CALL_STATUS['QUEUED'], CALL_STATUS['RINGING'], CALL_STATUS['CONNECTED']]
            ).acount()
            
            return {
                'date': today.isoformat(),
                'total_calls': total_calls,
                'answered_calls': answered_calls,
                'abandoned_calls': abandoned_calls,
                'active_calls': active_calls,
                'answer_rate': round((answered_calls / total_calls * 100), 2) if total_calls > 0 else 0,
            }
            
        except Exception as e:
            logger.error(f"Error getting today's call stats: {e}")
            return {}


class SystemStatsService:
    """
    Service for system-wide statistics
    """
    
    @staticmethod
    @cache_result(timeout=300)  # Cache for 5 minutes
    @handle_exceptions(default_response={})
    async def get_system_overview() -> Dict[str, Any]:
        """Get system overview statistics"""
        try:
            # Total calls today
            today_stats = await CallService.get_today_call_stats()
            
            # Active agents count
            active_agents = await Agent.objects.filter(
                is_active=True,
                status__in=[AGENT_STATUS['AVAILABLE'], AGENT_STATUS['ON_CALL'], AGENT_STATUS['WRAP_UP']]
            ).acount()
            
            # Total queues
            total_queues = await Queue.objects.filter(status='active').acount()
            
            # System uptime (simplified)
            system_uptime = await SystemStatsService._get_system_uptime()
            
            return {
                'today_calls': today_stats.get('total_calls', 0),
                'today_answered': today_stats.get('answered_calls', 0),
                'today_abandoned': today_stats.get('abandoned_calls', 0),
                'active_calls': today_stats.get('active_calls', 0),
                'active_agents': active_agents,
                'total_queues': total_queues,
                'system_uptime': system_uptime,
                'timestamp': timezone.now().isoformat(),
            }
            
        except Exception as e:
            logger.error(f"Error getting system overview: {e}")
            return {}
    
    @staticmethod
    async def _get_system_uptime() -> str:
        """Get system uptime in human readable format"""
        try:
            # Get the oldest queue event timestamp as proxy for system start time
            oldest_event = await QueueEvent.objects.order_by('timestamp').afirst()
            
            if oldest_event:
                uptime_seconds = (timezone.now() - oldest_event.timestamp).total_seconds()
                return OptimaxUtils.format_duration(int(uptime_seconds))
            else:
                return "Unknown"
                
        except Exception:
            return "Unknown"
    
    @staticmethod
    @handle_exceptions(default_response=[])
    async def get_performance_trends(days: int = 7) -> List[Dict[str, Any]]:
        """Get performance trends for the last N days"""
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=days-1)
        
        trends = []
        current_date = start_date
        
        while current_date <= end_date:
            day_calls = await CallSession.objects.filter(
                start_time__date=current_date
            ).values()
            
            total_calls = len(day_calls)
            answered_calls = len([c for c in day_calls if c['status'] == CALL_STATUS['COMPLETED']])
            abandoned_calls = len([c for c in day_calls if c['status'] == CALL_STATUS['ABANDONED']])
            
            answer_rate = (answered_calls / total_calls * 100) if total_calls > 0 else 0
            abandonment_rate = (abandoned_calls / total_calls * 100) if total_calls > 0 else 0
            
            trends.append({
                'date': current_date.isoformat(),
                'total_calls': total_calls,
                'answered_calls': answered_calls,
                'abandoned_calls': abandoned_calls,
                'answer_rate': round(answer_rate, 2),
                'abandonment_rate': round(abandonment_rate, 2),
            })
            
            current_date += timedelta(days=1)
            
        return trends