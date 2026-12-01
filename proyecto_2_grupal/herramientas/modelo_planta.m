function modelo = modelo_planta(carpeta)
% Entrada publica: identifica y valida sin toolboxes. Conserva los modelos anteriores.
  if nargin < 1
    carpeta = fullfile(fileparts(mfilename('fullpath')), '..', 'datos', 'identificacion');
  end
  modelo = identificar_csv(carpeta);
end
