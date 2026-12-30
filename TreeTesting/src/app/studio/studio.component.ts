import { AfterViewInit, Component, ElementRef, HostListener, ViewChild } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { ApiService } from '../services/api.service';
import { UserService } from '../services/user.service';
import { deviceKind } from '../models/device';

@Component({
  standalone: true,
  selector: 'app-studio',
  template: `
    <p role="alert" [hidden]="!error">{{error}}</p>
    <iframe #frame title="Исследование IA-IA" sandbox="allow-scripts allow-downloads allow-modals allow-forms"></iframe>`,
  styles: ['iframe{border:0;width:100%;height:calc(100dvh - 74px);display:block}']
})
export class StudioComponent implements AfterViewInit {
  @ViewChild('frame') frame!: ElementRef<HTMLIFrameElement>;
  error = '';
  private mode = this.route.snapshot.data['mode'];
  private id = this.route.snapshot.paramMap.get('id');
  private pending = false;
  private initial: any;
  private dirty = false;

  constructor(private api: ApiService, private http: HttpClient,
              private route: ActivatedRoute, private router: Router) {}

  async ngAfterViewInit() {
    if (this.mode !== 'participant' && !UserService.checkUser()) {
      await this.router.navigateByUrl('/login');
      return;
    }
    try {
      const [html, adapter] = await Promise.all(['IA-IA-Studio.html','service.js'].map(asset =>
        firstValueFrom(this.http.get('assets/studio/' + asset, {responseType:'text'}))));
      if (this.id && this.mode !== 'participant') {
        this.initial = await firstValueFrom(this.api.getTypeRequest(
          'studio/' + this.id + (this.mode === 'report' ? '/report' : '/author')));
      }
      // Only bundled code goes into srcdoc. Study data crosses the boundary as structured data.
      this.frame.nativeElement.srcdoc = html.replace('</body>', () => '<script>' + adapter + '</script></body>');
    } catch {
      this.error = 'Не удалось открыть исследование. Проверьте доступ и обновите страницу.';
    }
  }

  @HostListener('window:beforeunload', ['$event'])
  beforeUnload(event: BeforeUnloadEvent) {
    if (this.dirty) { event.preventDefault(); event.returnValue = true; }
  }

  canLeave() {
    return !this.dirty || confirm('Уйти без сохранения изменений?');
  }

  @HostListener('window:message', ['$event'])
  async receive(e: MessageEvent) {
    const win = this.frame?.nativeElement.contentWindow;
    if (!win || e.source !== win || e.origin !== 'null' || e.data?.channel !== 'ia-studio') return;
    const {action, body} = e.data;
    const send = (payload: any) => win.postMessage({channel:'ia-host', ...payload}, '*');
    if (action === 'ready') {
      send({mode:this.mode, initial:this.initial});
      return;
    }
    if (this.pending) return;
    if (this.mode === 'edit' && action === 'dirty') {this.dirty = true; return;}
    if (action === 'dashboard' && this.mode !== 'participant') {
      await this.router.navigateByUrl('/dashboard');
      return;
    }
    this.pending = true;
    try {
      if (action === 'save' && this.mode === 'edit') {
        const saved: any = await firstValueFrom(this.api.postTypeRequest(
          this.id ? 'studio/' + this.id + '/save' : 'studio/create', body));
        this.dirty = false;
        if (saved.id) await this.router.navigateByUrl('/dashboard');
      } else if (action === 'step' && this.mode === 'participant') {
        const result = await firstValueFrom(this.api.postTypeRequest(
          'studio/' + this.id + '/step', body, 'application/json', {'X-IA-Device':deviceKind()}));
        send({result});
      }
    } catch (e: any) {
      const reason = e?.error?.detail;
      send({failure:typeof reason==='string' ? reason : 'Не удалось сохранить данные. Повторите попытку.'});
    } finally { this.pending = false; }
  }
}
