import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
import { ProfileComponent } from './components/profile/profile.component';
import { NewSurveyComponent } from './components/surveys/new-survey/new-survey.component';
import { CommonModule } from '@angular/common';
import { LoginComponent } from './components/login/login.component';
import { SurveyResponseComponent } from './components/surveys/survey-response/survey-response.component';
import { AnalyticsComponent } from './components/analytics/survey-analytics/analytics.component';
import { HelpComponent } from './components/help/help.component';
import { EditSurveyComponent } from './components/surveys/edit-survey/edit-survey.component';

const studio = () => import('./studio/studio.component').then(m => m.StudioComponent);
const editStudio = {loadComponent:studio, data:{mode:'edit'}, canDeactivate:[(c:any) => c.canLeave()]};
const studioId = (_route:any, segments:any[]) => !!segments[1]?.path.startsWith('ia-');
const routes: Routes = [
  {path:'new-survey', ...editStudio},
  {path:'classic-survey', component:NewSurveyComponent},
  {path:'edit-survey/:id', canMatch:[studioId], ...editStudio},
  {path:'analytics/:id', canMatch:[studioId], loadComponent:studio, data:{mode:'report'}},
  {path:'survey/:id', canMatch:[studioId], loadComponent:studio, data:{mode:'participant'}},
  {path: 'dashboard', component: ProfileComponent},
  {path: 'login', component: LoginComponent},
  {path: 'survey/:id', component: SurveyResponseComponent},
  {path: 'analytics/:id', component: AnalyticsComponent},
  {path: 'help', component: HelpComponent},
  {path: 'edit-survey/:id', component: EditSurveyComponent},
  {path: '', redirectTo: '/dashboard', pathMatch: 'full'},
  {path: '**', redirectTo: '/dashboard'}
];

@NgModule({
  imports: [
    CommonModule,
    RouterModule.forRoot(routes)
  ],
  exports: [RouterModule]
})
export class AppRoutingModule { }
