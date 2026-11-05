function matlab_delaunay(root)
% Run MATLAB delaunay on build/dt_cases.mat; writes build/dt_matlab.mat.
% Used by tools/cgal_validate.py to check the Python triangulation.
S = load(fullfile(root, 'build', 'dt_cases.mat'));
C = S.cases;
tri = cell(size(C));
for k = 1:numel(C)
    P = C{k};
    w = warning('off', 'all');
    try
        tri{k} = delaunay(P(:, 1), P(:, 2));
    catch
        tri{k} = zeros(0, 3);
    end
    warning(w);
end
save(fullfile(root, 'build', 'dt_matlab.mat'), 'tri');
end
