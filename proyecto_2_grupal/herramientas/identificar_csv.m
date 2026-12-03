function modelo = identificar_csv(carpeta)
% Identificacion con funciones base. Los ensayos de validacion no intervienen en el ajuste.
  salida = fullfile(carpeta, 'modelo');
  if exist(fullfile(salida, 'modelo.json'), 'file')
    respaldo = fullfile(carpeta, 'modelos_anteriores', datestr(now, 'yyyymmdd_HHMMSS'));
    if exist(respaldo, 'dir'), error('Ya existe el respaldo %s', respaldo); end
    mkdir(respaldo); copyfile(fullfile(salida, '*'), respaldo);
  end
  if ~exist(salida, 'dir'), mkdir(salida); end
  fprintf('Identificacion: cargando indice y CSV\n');
  indice = indice_csv(fullfile(carpeta, 'indice.csv'));
  indice = indice(strcmp({indice.completo}, 'si'));
  if isempty(indice), error('No hay capturas completas'); end
  meta = jsondecode(fileread(strrep(fullfile(carpeta, indice(1).archivo), '.csv', '.json')));
  ts = meta.configuracion.ensayo.periodo_ms / 1000;
  datos = struct('archivo', {}, 'grupo', {}, 'nivel', {}, 't', {}, 'w', {}, 'w0', {}, 'angulo', {}, 'sigma', {});
  libres_w = []; libres_a = [];
  for i = 1:numel(indice)
    x = leer_captura(fullfile(carpeta, indice(i).archivo));
    if strcmp(indice(i).grupo, 'caida_libre')
      for j = 5:5:size(x, 1)
        if x(j,1)<0.1 || ~isfinite(x(j,3)) || x(j,3)<=50, continue; end
        cerca = abs(x(:,1)-x(j,1)) <= 0.1 & isfinite(x(:,3)) & x(:,3)>50;
        if sum(cerca)<5 || ~isfinite(x(j,3)), continue; end
        p = polyfit(x(cerca,1), x(cerca,3), 1);
        libres_w(end+1,1) = x(j,3); libres_a(end+1,1) = -p(1);
      end
      continue;
    end
    k = find(x(:,2)~=x(1,2), 1);
    if isempty(k) || ~isfinite(x(k,3)), error('Sin escalon o RPM inicial valida: %s', indice(i).archivo); end
    antes = x(1:k-1,3); antes = antes(isfinite(antes));
    sigma = max(1, 1.4826*median(abs(antes-median(antes))));
    datos(end+1) = struct('archivo', indice(i).archivo, 'grupo', indice(i).grupo, ...
      'nivel', indice(i).nivel, 't', x(k:end,1)-x(k,1), 'w', x(k:end,3), ...
      'w0', x(k,3), 'angulo', x(end,2), 'sigma', sigma);
  end
  if numel(libres_w)<3, error('Faltan caidas libres'); end
  % Regresion fisicamente no negativa; no se recortan coeficientes despues del ajuste.
  A = [ones(size(libres_w)), libres_w];
  candidatos = [A\libres_a, [max(0,mean(libres_a));0], [0;max(0,libres_w\libres_a)]];
  costos = inf(1,3);
  for j=1:3
    if all(candidatos(:,j)>=0), costos(j)=mean((A*candidatos(:,j)-libres_a).^2); end
  end
  [~,j]=min(costos); c=candidatos(1,j); b=max(1e-6,candidatos(2,j));
  ajuste = datos(~strcmp({datos.grupo}, 'validacion'));
  % Separar antes de estimar D y tau evita ajustar mirando la validacion.
  % Las caidas libres solo estiman c y b; los escalones estiman el freno.
  fprintf('Identificacion: %d ensayos de ajuste, friccion c=%.3f b=%.5f\n',numel(ajuste),c,b);
  validacion = datos(strcmp({datos.grupo}, 'validacion'));
  angulos = unique([ajuste.angulo]);
  if numel(angulos)<3 || isempty(validacion), error('Faltan angulos de ajuste o validaciones'); end
  % Horizonte observable: ultimo punto positivo de cada captura. No es un limite fisico de tau.
  horizontes = arrayfun(@(d) max(d.t(isfinite(d.w) & d.w>50)), ajuste);
  limite_tau = max(horizontes);
  rejilla = [0, logspace(log10(ts/10),log10(limite_tau),60)];
  taus = [0,0]; perfiles = cell(1,2);
  % Dos niveles observados: se estima un retardo efectivo por nivel, sin atribuirlo solo al servo.
  for vuelta=1:4
    fprintf('Perfil de tau: iteracion %d/4\n',vuelta);
    for nivel=1:2
      costos=zeros(size(rejilla));
      for j=1:numel(rejilla)
        prueba=taus; prueba(nivel)=rejilla(j);
        costos(j)=evaluar(ajuste,angulos,prueba,c,b);
      end
      [~,j]=min(costos); taus(nivel)=rejilla(j); perfiles{nivel}=costos;
    end
  end
  [~,D]=evaluar(ajuste,angulos,taus,c,b);
  fprintf('Perfiles calculados: tau alto %.6g bajo %.6g\n',taus);
  % Perfil final manteniendo el otro nivel fijo. Banda de sensibilidad, NO intervalo de confianza.
  diagnostico=struct();
  for nivel=1:2
    costos=zeros(size(rejilla));
    for j=1:numel(rejilla)
      prueba=taus; prueba(nivel)=rejilla(j); costos(j)=evaluar(ajuste,angulos,prueba,c,b);
    end
    banda=rejilla(costos<=min(costos)*1.05+eps);
    nombre=nivel_nombre(nivel);
    diagnostico.(nombre)=struct('tau_s',taus(nivel),'banda_sensibilidad_5pct_s',[min(banda),max(banda)], ...
      'limite_observable_s',limite_tau,'toca_limite',any(banda==limite_tau), ...
      'respuesta_no_resuelta',min(banda)<ts,'costo_minimo',min(costos));
  end
  % Comparacion de estructura sobre AJUSTE, no se elige mirando las cuatro validaciones.
  paso_lineal = angulos(:)-min(angulos);
  K = [ones(size(paso_lineal)),paso_lineal]\D(:);
  escala = D(end);
  if escala<=0, error('No se identifico autoridad de freno positiva'); end
  % Transferencia equivalente para u = desaceleracion solicitada / Dmax.
  tau = max(ts,mean(taus));
  polos_s=[-b,-1/tau]; polos_z=exp(polos_s*ts);
  [num_z,den_z]=zoh(escala,b,tau,ts);
  niveles_rpm=[median([ajuste(strcmp({ajuste.nivel},'alto')).w0]), ...
               median([ajuste(strcmp({ajuste.nivel},'bajo')).w0])];
  filas=struct('archivo',{},'nivel',{},'freno',{},'w0',{},'D',{},'tau',{},'rmse',{});
  for i=1:numel(ajuste)
    d=ajuste(i); n=1+strcmp(d.nivel,'bajo'); a=interp1(angulos,D,d.angulo);
    pred=trayectoria(d.t,d.w0,a,taus(n),c,b); usar=isfinite(d.w)&d.w>50;
    filas(end+1)=struct('archivo',d.archivo,'nivel',d.nivel,'freno',d.angulo,'w0',d.w0, ...
      'D',a,'tau',taus(n),'rmse',sqrt(mean((d.w(usar)-pred(usar)).^2)));
  end
  v=struct('archivo',{},'freno',{},'rmse',{},'parada_medida',{},'parada_modelo',{},'rmse_relativo',{});
  fprintf('Generando validacion y figuras\n');
  curvas=struct('archivo',{},'t_s',{},'rpm_medida',{},'rpm_modelo',{});
  for i=1:numel(validacion)
    d=validacion(i); n=1+strcmp(d.nivel,'bajo'); a=interp1(angulos,D,d.angulo);
    pred=trayectoria(d.t,d.w0,a,taus(n),c,b); usar=isfinite(d.w)&d.w>0;
    rmse=sqrt(mean((d.w(usar)-pred(usar)).^2));
    v(end+1)=struct('archivo',d.archivo,'freno',d.angulo,'rmse',rmse, ...
      'parada_medida',parada(d.t,d.w),'parada_modelo',parada(d.t,pred),'rmse_relativo',rmse/d.w0);
    for j=1:numel(d.t)
      curvas(end+1)=struct('archivo',d.archivo,'t_s',d.t(j),'rpm_medida',d.w(j),'rpm_modelo',pred(j));
    end
  end
  perfiles_tabla=struct('nivel',{},'tau_s',{},'costo',{});
  for n=1:2
    for j=1:numel(rejilla)
      prueba=taus; prueba(n)=rejilla(j);
      perfiles_tabla(end+1)=struct('nivel',nivel_nombre(n),'tau_s',rejilla(j),'costo',evaluar(ajuste,angulos,prueba,c,b));
    end
  end
  % Ganancias iniciales para rad/s y accion normalizada; requieren comprobacion experimental.
  Ku_rad=escala*2*pi/60; wc=1/(4*max([taus,ts]));
  kp=wc/Ku_rad; ki=kp*b;
  modelo=struct('version',2,'fecha',datestr(now,'yyyy-mm-ddTHH:MM:SS'),'ts_s',ts, ...
    'ecuacion','dw/dt=-c-b*w-a; tau_nivel*da/dt+a=D(theta), D monotona por tramos', ...
    'friccion',struct('c_rpm_s',c,'b_1_s',b), ...
    'freno',struct('angulos_deg',angulos,'desaceleraciones_rpm_s',D, ...
      'contacto_observado_deg',min(angulos),'liberado_deg',meta.configuracion.servo.liberado_deg, ...
      'maximo_deg',max(angulos),'tau_s',tau,'tau_alto_s',taus(1),'tau_bajo_s',taus(2),'rpm_niveles',niveles_rpm), ...
    'identificacion',struct('n_ajuste',numel(ajuste),'n_validacion',numel(validacion),'n_caidas',sum(strcmp({indice.grupo},'caida_libre')), ...
      'metodo','Perfil de tau hasta horizonte observado; D por minimos cuadrados robustos y regresion isotona; validacion separada', ...
      'tau',diagnostico,'lineal_comparacion_k',K(2),'lineal_comparacion_intercepto',K(1)), ...
    'pid',struct('entrada','u=desaceleracion solicitada/Dmax; inversa de tabla para ordenar servo', ...
      'G_s',sprintf('-%.6g/((s+%.6g)(%.6g*s+1)) RPM; equivalente nominal',escala,b,tau), ...
      'Ku_rpm_s',escala,'Ku_rad_s2',Ku_rad,'polos_s',polos_s,'polos_z',polos_z, ...
      'numerador_z',num_z,'denominador_z',den_z,'kp',kp,'ki',ki,'kd',0,'tf_s',max(ts,tau/2), ...
      'ganancias_experimentales',false), ...
    'validacion_rmse_rpm',mean([v.rmse]),'validacion_rmse_relativo',mean([v.rmse_relativo]));
  tabla(fullfile(salida,'escalones.csv'),filas); tabla(fullfile(salida,'validacion.csv'),v);
  tabla(fullfile(salida,'validacion_curvas.csv'),curvas);
  tabla(fullfile(salida,'perfiles_tau.csv'),perfiles_tabla);
  fid=fopen(fullfile(salida,'friccion.csv'),'w'); fprintf(fid,'rpm,desaceleracion_rpm_s\n');
  fprintf(fid,'%.9g,%.9g\n',[libres_w,libres_a]'); fclose(fid);
  fid=fopen(fullfile(salida,'modelo.json'),'w'); fprintf(fid,'%s\n',jsonencode(modelo,'PrettyPrint',true)); fclose(fid);
  fprintf('Modelo v2: Dmax %.1f RPM/s; tau alto %.4g, bajo %.4g s; validacion %.1f RPM\n',escala,taus,modelo.validacion_rmse_rpm);
  fprintf('PI inicial rad/s: kp %.6g, ki %.6g. No validado en hardware.\n',kp,ki);
end

function [costo,D]=evaluar(datos,angulos,taus,c,b)
  % Para cada pareja de tau se ajusta una D por angulo compartida por ambos
  % niveles. Se comparan trayectorias integradas, no derivadas ruidosas de RPM.
  m=numel(angulos); numer=zeros(1,m); denom=zeros(1,m);
  % Huber IRLS con escala de ruido anterior al freno. Todas las capturas conservan peso positivo.
  D=zeros(1,m);
  for iter=1:4
    numer(:)=0; denom(:)=0;
    for i=1:numel(datos)
      d=datos(i); usar=isfinite(d.w)&d.w>50; t=d.t(usar); w=d.w(usar);
      j=find(angulos==d.angulo); n=1+strcmp(d.nivel,'bajo');
      [libre,h]=base(t,d.w0,taus(n),c,b); escala=max(d.sigma,0.03*d.w0);
      if iter==1, pesos=ones(size(t)); else
        r=abs((libre-D(j)*h-w)/escala); pesos=min(1,1.5./max(r,eps));
      end
      % Normalizar por captura impide que un frenado largo domine solo por
      % tener mas filas. La escala de ruido conserva comparabilidad entre niveles.
      pesos=pesos/(numel(t)*escala^2);
      numer(j)=numer(j)+sum(pesos.*h.*(libre-w)); denom(j)=denom(j)+sum(pesos.*h.^2);
    end
    D=isotona(max(0,numer./max(denom,eps)),denom);
  end
  costo=0;
  for i=1:numel(datos)
    d=datos(i); usar=isfinite(d.w)&d.w>50; n=1+strcmp(d.nivel,'bajo'); j=find(angulos==d.angulo);
    [libre,h]=base(d.t(usar),d.w0,taus(n),c,b);
    r=abs((libre-D(j)*h-d.w(usar))/max(d.sigma,0.03*d.w0));
    costo=costo+mean(min(r,1.5).^2+3*max(0,r-1.5));
  end
  costo=costo/numel(datos);
end

function y=isotona(y,peso)
  % Pool adjacent violators: D no decrece al aumentar el angulo.
  valores=y; pesos=max(peso,eps); inicio=1:numel(y); fin=inicio; n=numel(y); j=1;
  while j<n
    if valores(j)<=valores(j+1), j=j+1; continue; end
    valores(j)=(valores(j)*pesos(j)+valores(j+1)*pesos(j+1))/(pesos(j)+pesos(j+1));
    pesos(j)=pesos(j)+pesos(j+1); fin(j)=fin(j+1);
    valores(j+1)=[]; pesos(j+1)=[]; inicio(j+1)=[]; fin(j+1)=[]; n=n-1; j=max(1,j-1);
  end
  for j=1:n, y(inicio(j):fin(j))=valores(j); end
end

function [libre,h]=base(t,w0,tau,c,b)
  % Solucion analitica omega = libre - D*h: friccion c+b*omega y freno de
  % primer orden, inicialmente liberado. Separar h permite estimar D linealmente
  % con tau fijo; tau=0 representa accion instantanea, no un tiempo negativo.
  e=exp(-b*t); libre=w0*e+c*expm1(-b*t)/b;
  h=-expm1(-b*t)/b;
  if tau>0
    p=1/tau;
    if abs(b-p)<1e-6, h=h-t.*e; else, h=h-(exp(-p*t)-e)/(b-p); end
  end
end
function w=trayectoria(t,w0,D,tau,c,b)
  [libre,h]=base(t,w0,tau,c,b); w=max(0,libre-D*h);
end
function t=parada(tt,w)
  k=find(w<=0,1); if isempty(k), t=NaN; else, t=tt(k); end
end
function nombre=nivel_nombre(n)
  if n==1, nombre='alto'; else, nombre='bajo'; end
end
function x=leer_captura(ruta)
  fid=fopen(ruta,'r'); if fid<0, error('No existe %s',ruta); end
  fgetl(fid); d=textscan(fid,'%f %f %f','Delimiter',',','TreatAsEmpty',{'nan','-nan'}); fclose(fid);
  x=[d{1}/1000,d{2},d{3}];
end
function filas=indice_csv(ruta)
  lineas=strsplit(strtrim(fileread(ruta)),sprintf('\n')); campos=strsplit(strtrim(lineas{1}),','); filas=struct();
  for i=2:numel(lineas)
    valores=strsplit(strtrim(lineas{i}),',','CollapseDelimiters',false);
    for j=1:numel(campos), filas(i-1).(campos{j})=valores{j}; end
  end
end
function tabla(ruta,filas)
  fid=fopen(ruta,'w'); campos=fieldnames(filas); fprintf(fid,'%s\n',strjoin(campos',','));
  for i=1:numel(filas)
    valores=cell(size(campos));
    for j=1:numel(campos)
      v=filas(i).(campos{j}); if isnumeric(v), v=sprintf('%.9g',v); end
      valores{j}=v;
    end
    fprintf(fid,'%s\n',strjoin(valores',','));
  end
  fclose(fid);
end
function [num,den]=zoh(K,b,tau,ts)
  p=1/tau; e1=exp(-b*ts); e2=exp(-p*ts);
  N=@(z) (z-e1).*(z-e2)/(b*p)+(z-1).*(z-e2)/(b*(b-p))+(z-1).*(z-e1)/(p*(p-b));
  n0=N(0); n1=N(1)-n0; num=-K/tau*[n1,n0]; den=[1,-e1-e2,e1*e2];
end
