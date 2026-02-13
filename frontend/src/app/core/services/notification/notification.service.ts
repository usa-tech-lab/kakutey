import { Injectable, NgZone, OnDestroy, inject } from '@angular/core';
import { Observable, Subject } from 'rxjs';
import { filter, map } from 'rxjs/operators';
import { APP_CONFIG } from '../../../../environments/environment';

interface SseEvent {
  type: string;
  timestamp: string;
  data: Record<string, unknown>;
}

@Injectable({ providedIn: 'root' })
export class NotificationService implements OnDestroy {
  private eventSource: EventSource | null = null;
  private events$ = new Subject<SseEvent>();
  private ngZone = inject(NgZone);
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.connect();
  }

  private connect(): void {
    this.eventSource = new EventSource(`${APP_CONFIG.apiUrl}/events`);

    this.eventSource.onmessage = (event: MessageEvent) => {
      const parsed: SseEvent = JSON.parse(event.data);
      this.ngZone.run(() => this.events$.next(parsed));
    };

    this.eventSource.onerror = () => {
      this.eventSource?.close();
      this.eventSource = null;
      this.reconnectTimer = setTimeout(() => this.connect(), 3000);
    };
  }

  on(eventType: string): Observable<void> {
    return this.events$.pipe(
      filter((e) => e.type === eventType),
      map(() => void 0)
    );
  }

  ngOnDestroy(): void {
    this.eventSource?.close();
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
    }
  }
}
