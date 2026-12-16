%% ============================================================
%  Central-bank forecast-error / ENSO regression
%
%  Standardized CB forecast input:
%     data/<country>/processed/forecasts.csv
%
%  Required forecast variables:
%     country
%     report
%     target
%     variable
%     forecast
%     h
%
%  Output:
%     Treg
%
%  Each row of Treg is one CB forecast for one target quarter.
%% ============================================================

clear

flag_previous_ENSO = 1;
flag_HeatDry       = 0;
flag_CPI           = 1;
flag_GDP           = 0;
flag_KF            = 1;

ttl = '';
if flag_previous_ENSO, ttl = 'previous ';     end
if flag_HeatDry,       ttl = [ttl 'HeatDry']; else, ttl = [ttl 'ENSO']; end

%% Settings
c_codes   = [ "COL","THA","BRA","PER","ZAF","CHL","EGY","IND","MEX","PHL"];
c_years   = [ 2022  2022  2022  2015  2022  2022  2022  2022  2022  2022 ];
n_c       = numel(c_codes);

for i_country = 1:n_c                                     % select country
    c_code    = c_codes(i_country);
    c_year    = c_years(i_country) + "Q4";
    country   = c_code;
%   if strcmp(country,"MEX"), continue, end

    file_root  = '/Users/ti/Sites/GitHub/TRP_image_CB';
    file_CB    = sprintf('%s/ti/merged_poppy_priority_v2/%s/forecasts.csv',...
        file_root,c_code);
    % file_CB  = fullfile("..","data",c_code,"processed","forecasts.csv");
    file_macro = '../data/gvar_panel_streamlit (8 + EGY + PER).csv';
    TM         = readtable(file_macro,'VariableNamingRule','preserve');
    TKF        = read_KF_forecasts(fullfile("..","data", ...
        c_code,c_code + "_kf_historical_forecast_vintages_ENSO.csv"));
    TCB        = readtable(file_CB,'VariableNamingRule','preserve');

    [Tcoef_CPI,Treg_CPI] = fit_CB_KF_ENSO( c_code, "CPI", TCB, TKF, TM, flag_previous_ENSO );

    %% Plot forecasts
    flag_plot_forecasts = 0;
    if flag_plot_forecasts
        fig = figure(3100+i_country-1); fig.Name = c_code;
        subplot(2,3,1)
        % plot_CB_forecasts_ENSO(c_code,"CPI","2023Q4",TCB,TM,2,9)
        plot_CB_forecasts_ENSO(c_code,"CPI",c_year,TCB,TM,2,9)
        subplot(2,3,4)
        % plot_CB_forecasts_ENSO(c_code,"CPI","2023Q4",TCB,TM,2,9,true)
        plot_CB_forecasts_ENSO(c_code,"CPI",c_year,TCB,TM,2,9,true)
        subplot(2,3,2)
        plot_CB_forecasts_ENSO(c_code,"CPI","2023Q4",TKF,TM,2,9)
        % plot_CB_forecasts_ENSO(c_code,"CPI",c_year,  TCB,TM,2,9)
        subplot(2,3,5)
        plot_CB_forecasts_ENSO(c_code,"CPI","2023Q4",TKF,TM,2,9,true)
        % plot_CB_forecasts_ENSO(c_code,"CPI",c_year,  TCB,TM,2,9,true)
        subplot(2,3,3)
        plot_CB_forecasts_ENSO(c_code,"CPI","2026Q1",TCB,TM,2,9) %       El Nino
        subplot(2,3,6)
        plot_CB_forecasts_ENSO(c_code,"CPI","2026Q1",TKF,TM,2,9) %       El Nino
    end

    %% Keep selected country's macro data
    TM = TM(string(TM.country) == c_code,:);
    TM.target_qtr = string(year(TM.quarter)) + "Q" + string(quarter(TM.quarter));

    %% Convert standardized forecast table to analysis names
    Tforecast             = table;
    Tforecast.country     = string(TCB.country);
    Tforecast.report_qtr  = string(TCB.report);
    Tforecast.target_qtr  = string(TCB.target);
    Tforecast.horizon     = TCB.h;
    Tforecast.variable    = upper(string(TCB.variable));
    Tforecast.CB_forecast = TCB.forecast;

    %% Add actual GDP/CPI from macro panel
    actual = nan(height(Tforecast),1);

    for i = 1:height(Tforecast)
        j = find(TM.target_qtr == Tforecast.target_qtr(i),1);
        if isempty(j), continue, end

        switch Tforecast.variable(i)
            case "GDP"
                actual(i) = TM.GDP_YoY(j);
            case "CPI"
                actual(i) = TM.CPI_YoY(j);
        end
    end

    Tforecast.actual = actual;

    % Forecast error
    %
    % Positive error:
    % actual outcome was HIGHER than central-bank forecast

    Tforecast.error = Tforecast.actual - Tforecast.CB_forecast;
    Tforecast       = add_VARX_forecasts(TM, Tforecast, 8);

    %% Add ENSO at forecast origin
    ENSO = nan(height(Tforecast),1); CPI = ENSO; GDP = ENSO; KF = ENSO;

    if flag_HeatDry
        TM_climate = TM.HeatDry;
    else
        TM_climate = TM.ENSO;
    end

    for i = 1:height(Tforecast)
        report_qtr    = Tforecast.report_qtr(i);
        report_qtr_h1 = qstring(qnum(report_qtr) + 1);     % one quarter after report qtr (h=1)

        if flag_previous_ENSO
            enso_qtr  = qstring(qnum(report_qtr) - 1);     % one quarter before
        else
            enso_qtr  = report_qtr;
        end

        j  = find(TM.target_qtr == enso_qtr, 1);
        J  = find(TKF.report    == report_qtr & TKF.h == 1 & ...
            TKF.variable  == "CPI",    1);
        i1 = find(Tforecast.target_qtr == report_qtr_h1,1);

        if ~isempty(j)
            ENSO(i) = TM_climate(j);
            CPI( i) = TM.CPI_YoY(j);
            GDP( i) = TM.GDP_YoY(j);
        end

        if ~isempty(J)
            %       KF(  i) = TKF.forecast(J);
            KF(  i) = TKF.forecast(J) - TKF.forecast_enso_zero(J)*1;
        end

        Tforecast.VARX_CPI(i) = Tforecast.VARX_CPI(i1);
    end

    Tforecast.ENSO = ENSO;
    Tforecast.CPI  = CPI;
    Tforecast.GDP  = GDP;
    Tforecast.KF   = KF;
    Treg0          = Tforecast;
    Treg0.VARX_CPI(:) = 0;

    %% Remove observations without actual outcomes or ENSO
    flag_error_analysis = 1;

    if flag_error_analysis
        Treg = Tforecast( ...
            ~isnan(Tforecast.actual ) & ...
            ~isnan(Tforecast.ENSO   ),:);

        if flag_CPI, Treg = Treg(~isnan(Treg.CPI),:); end
        if flag_GDP, Treg = Treg(~isnan(Treg.GDP),:); end

        %% Sort
        Treg = sortrows(Treg, {'variable','horizon','report_qtr'});

        %% Sample sizes
        fprintf('\n%s forecast-error sample sizes\n\n',c_code)

        for variable = ["GDP","CPI"]
            fprintf('\n%s\n',variable)
            for h = 0:9
                N = sum(Treg.variable == variable & ...
                    Treg.horizon == h);

                if N > 0
                    fprintf('h = %d: N = %d\n',h,N)
                end
            end
        end

        %% ENSO regressions / plots

        if any(Treg.variable == "GDP")
            hmax = max(Treg.horizon(Treg.variable == "GDP"));
            plot_ENSO_error("GDP",flag_CPI,flag_GDP,flag_KF,Treg,1:hmax,3010,ttl)
        end

        if any(Treg.variable == "CPI")
            %   hmax = max(Treg.horizon(Treg.variable == "CPI"));
            hmax = 8;
            plot_ENSO_error("CPI",flag_CPI,flag_GDP,flag_KF,Treg,1:hmax,3011,ttl)
        end

        %% ENSO peak event study

        % plot_CB_forecasts_ENSO("BRA","CPI","2023Q4",2,9) % NG
    end

    %% Create tables
    [Tplot,Tcoef] = make_CPI_correction_tables(Treg0,8);

    writetable(Tplot,'CPI_plot_data.xlsx','Sheet',country);
    writetable(Tcoef,'CPI_regression_coefficients.xlsx','Sheet',country);

    %% Plot historical
    if strcmp(country,"ZAF")
        report  = "2016Q3"; % ZAF: 2016Q3 flag_previous_ENSO=1 is good
    else
        report  = "2015Q2"; % El Nino 2015-16 (strong)
        report  = "2016Q2"; % THA: 2016Q2 flag_previous_ENSO=1 is good
    end

    TP1 = Tplot( string(Tplot.country)    == country & ...
        string(Tplot.report_qtr) == report, :);
    q0  = quarter_num(report);
    q   = q0 + TP1.horizon;
    labels  = strings(size(q));
    for i = 1:length(q)
        labels(i) = quarter_str(q(i));
    end

    fig = figure(3200+100+i_country-1); fig.Name = country + " " + report; clf
    plot(TP1.horizon,TP1.CB_forecast,      'LineWidth',2), hold on
    plot(TP1.horizon,TP1.CPI_ENSO,         'LineWidth',2)
    plot(TP1.horizon,TP1.CPI_ENSO_CPI,     'LineWidth',2)
    plot(TP1.horizon,TP1.CPI_ENSO_CPI_KF1, 'LineWidth',2)
    plot(TP1.horizon,TP1.actual,'ko--','MarkerFaceColor','k','LineWidth',1.5), hold off

    yline(0)
    xlabel('Quarter'), ylabel('CPI YoY (%)'), grid on
    legend('Central bank', 'CB + ENSO correction', 'CB + ENSO + CPI', ...
        'CB + ENSO + CPI + KF', 'Location','best')
    title(sprintf('%s Forecasts Starting from %s',country,report))
    xticks(TP1.horizon), xticklabels(labels)
    fontsize(scale=1.5)

    %% Plot forecast
    report  = "2026Q2";

    TP2 = apply_CPI_correction_models(Treg0,Tcoef,country,report,8);

    q0  = quarter_num(report);
    q   = q0 + TP2.horizon;
    labels  = strings(size(q));
    for i = 1:length(q)
        labels(i) = quarter_str(q(i));
    end

    fig = figure(3200+200+i_country-1); fig.Name = country + " " + report;
    plot(TP2.horizon,TP2.CB_forecast,         '-o','LineWidth',2), hold on
    plot(TP2.horizon,TP2.CPI_ENSO,            '-o','LineWidth',2)
    plot(TP2.horizon,TP2.CPI_ENSO_CPI,        '-o','LineWidth',2)
    plot(TP2.horizon,TP2.CPI_ENSO_CPI_KF1,    '-o','LineWidth',2), hold off
    xlabel('Quarter'), ylabel('CPI YoY (%)'), grid on
    legend('Central bank', 'CB + ENSO correction', 'CB + ENSO + CPI', ...
        'CB + ENSO + CPI + KF', 'Location','best')
    title(sprintf('%s Forecasts Starting from %s',country,report))
    xticks(TP2.horizon), xticklabels(labels)
    fontsize(scale=1.5)
end

keyboard, return

% HELPER FUNCTIONS
function n = quarter_num(q)

    q = string(q);

    year = str2double(extractBefore(q,"Q"));
    quarter = str2double(extractAfter(q,"Q"));

    n = 4*year + quarter;

end

function q = quarter_str(n)

    year = floor((n-1)/4);
    quarter = n - 4*year;

    q = string(year) + "Q" + string(quarter);

end

%% ============================================================
% Table construction for models and plotting
%% ============================================================

function [Tplot,Tcoef] = make_CPI_correction_tables(Treg,max_h)
% MAKE_CPI_CORRECTION_TABLES
% Fits models for the CB CPI forecast error:
%       error = actual - CB_forecast
% separately by:
%       country x horizon
% and constructs a plot-ready table.
%
% Corrected CPI forecast:
%       CPI_corrected = CB_forecast + predicted_error
%
% INPUT
% -----
% Treg
%   Existing regression table containing:
%
%   country
%   report_qtr
%   target_qtr
%   horizon
%   variable
%   CB_forecast
%   actual
%   error
%   VARX_GDP
%   VARX_CPI
%   VARX_FX
%   VARX_EX
%   ENSO
%   CPI
%   GDP
%   KF
%
% max_h
%   Maximum forecast horizon, e.g. 8.
%
% OUTPUT
% ------
% Tplot
%   Plot-ready data with predicted errors and corrected CPI
%   forecasts for each model.
%
% Tcoef
%   Regression coefficients by country/model/horizon.


if nargin < 2, max_h = 8; end

%% Keep CPI only
T = Treg(string(Treg.variable) == "CPI" & ...
         Treg.horizon >= 0 & ...
         Treg.horizon <= max_h, :);

%% ==========================================================
% Construct KF1
%
% KF1 = KF forecast at h=1 for that report vintage.
% It is repeated across all horizons belonging to that report.
% ===========================================================

T.KF1     = nan(height(T),1);
countries = unique(string(T.country));

for ic = 1:length(countries)
    country = countries(ic);

    reports = unique( string( T.report_qtr( string(T.country)==country ) ) );

    for ir = 1:length(reports)
        report = reports(ir);
        idx_report = string(T.country) == country & ...
                     string(T.report_qtr) == report;
        idx_h1     = idx_report & T.horizon == 1;

        if nnz(idx_h1) == 1
            KF1               = T.KF(idx_h1);
            T.KF1(idx_report) = KF1;
        end
    end
end

%% Models
model_names = [
    "ENSO"
    "ENSO_GDP"
    "ENSO_CPI"
    "ENSO_CPI_KF1"
    "ENSO_VARX"
];
formulas = [
    "error ~ ENSO"
    "error ~ ENSO + GDP"
    "error ~ ENSO + CPI"
    "error ~ ENSO + CPI + KF1"
    "error ~ ENSO + VARX_CPI"
];

%% Initialize plot table
Tplot = T;

for im = 1:length(model_names)
    model = model_names(im);
    Tplot.("pred_error_" + model) = nan(height(Tplot),1);
    Tplot.("CPI_"        + model) = nan(height(Tplot),1);
end

Tcoef = table;

%% Fit each country x horizon x model
for ic = 1:length(countries)
    country = countries(ic);
    fprintf('\n========================================\n');
    fprintf('%s\n',country);
    fprintf('========================================\n');

    for h = 1:max_h
        idx_h = ...
            string(T.country) == country & ...
            T.horizon == h;


        for im = 1:length(model_names)

            model   = model_names(im);
            formula = formulas(im);

            % Select regression data
            Tr = T(idx_h,:);

            % fitlm automatically removes rows with missing
            % predictor/response values.
            try
                mdl = fitlm( Tr, char(formula));
            catch ME
                fprintf( '%s h=%d: regression failed: %s\n', model, h, ME.message );
                continue
            end

            %% -----------------------------------------------
            % Number of observations actually used
            % -----------------------------------------------
            N = mdl.NumObservations;
            if N < 5, continue, end

            %% -----------------------------------------------
            % Store predicted error for ALL compatible rows
            % at this country/horizon.
            % -----------------------------------------------
            try
                ehat = predict(mdl,Tplot(idx_h,:));
            catch
                continue
            end

            pred_name = "pred_error_" + model;
            CPI_name  = "CPI_"        + model;
            Tplot.(pred_name)(idx_h) = ehat;

            % error = actual - CB
            %
            % Therefore:
            %
            % predicted actual =
            % CB + predicted error

            Tplot.(CPI_name)(idx_h) = Tplot.CB_forecast(idx_h) + ehat;

            %% -----------------------------------------------
            % Extract coefficients into a portable row
            % -----------------------------------------------
            C = mdl.Coefficients;
            B = struct;

            B.country = country;
            B.model   = model;
            B.horizon = h;

            B.intercept  = 0;
            B.b_ENSO     = 0;
            B.b_GDP      = 0;
            B.b_CPI      = 0;
            B.b_KF1      = 0;
            B.b_VARX_CPI = 0;

            names = string(C.Properties.RowNames);

            for j = 1:height(C)
                name = names(j);
                b    = C.Estimate(j);

                switch name
                    case "(Intercept)"
                        B.intercept = b;
                    case "ENSO"
                        B.b_ENSO = b;
                    case "GDP"
                        B.b_GDP = b;
                    case "CPI"
                        B.b_CPI = b;
                    case "KF1"
                        B.b_KF1 = b;
                    case "VARX_CPI"
                        B.b_VARX_CPI = b;
                end
            end

            B.N    = N;
            B.R2   = mdl.Rsquared.Ordinary;
            B.RMSE = mdl.RMSE;

            % Append
            Tb    = struct2table(B);
            Tcoef = [ Tcoef ; Tb ];

            fprintf('%-20s h=%d  N=%2d  R2=%5.3f\n',model,h,N,B.R2);
        end
    end
end

%% ==========================================================
% Sort
% ===========================================================

Tplot = sortrows(Tplot,{'country','report_qtr','horizon'});
Tcoef = sortrows(Tcoef,{'country','model','horizon'});

end

function TP = apply_CPI_correction_models( ...
    Treg,Tcoef,country,report,max_h)

if nargin < 5
    max_h = 8;
end

%% Select current forecast vintage

TP = Treg( ...
    string(Treg.country)    == country & ...
    string(Treg.report_qtr) == report & ...
    string(Treg.variable)   == "CPI" & ...
    Treg.horizon >= 0 & ...
    Treg.horizon <= max_h, :);

TP = sortrows(TP,"horizon");

if isempty(TP)
    error("No rows found for %s %s",country,report)
end


%% Get KF forecast at h=1 and repeat it across horizons

TP.KF1 = nan(height(TP),1);

idx1 = TP.horizon == 1;

if nnz(idx1) == 1
    TP.KF1(:) = TP.KF(idx1);
end


%% Models available for this country

models = unique( ...
    string(Tcoef.model( ...
        string(Tcoef.country) == country)), ...
    'stable');


%% Apply each horizon-specific regression

for im = 1:length(models)

    model = models(im);

    pred_name = "pred_error_" + model;
    CPI_name  = "CPI_" + model;

    TP.(pred_name) = nan(height(TP),1);
    TP.(CPI_name)  = nan(height(TP),1);


    for i = 1:height(TP)

        h = TP.horizon(i);

        % h=0 is observed/current CPI, not a future correction
        if h < 1
            continue
        end


        idxB = ...
            string(Tcoef.country) == country & ...
            string(Tcoef.model)   == model & ...
            Tcoef.horizon         == h;

        if nnz(idxB) ~= 1
            continue
        end

        B = Tcoef(idxB,:);


        %% Predicted CB forecast error
        %
        % Existing convention:
        %
        % error = actual - CB_forecast

        ehat = ...
            B.intercept ...
            + B.b_ENSO     * TP.ENSO(i) ...
            + B.b_GDP      * TP.GDP(i) ...
            + B.b_CPI      * TP.CPI(i) ...
            + B.b_KF1      * TP.KF1(i) ...
            + B.b_VARX_CPI * TP.VARX_CPI(i);


        TP.(pred_name)(i) = ehat;


        %% Corrected CPI forecast
        %
        % actual = CB + error

        TP.(CPI_name)(i) = ...
            TP.CB_forecast(i) + ehat;

    end

end

end

%% ============================================================
% Model fit
%% ============================================================

% VARX forecasts uses last ENSO, Y for horizon h=1:max_h
function Treg = add_VARX_forecasts(TM,Treg,max_h)
% ADD_VARX_FORECASTS
%
% For every report vintage in Treg:
%
%   1. use macro data only through report_quarter
%   2. estimate VARX(1):
%
%      Y(t) = c + A Y(t-1) + D ENSO(t) + e(t)
%
%      Y = [GDP_YoY CPI_YoY FX_YoY EX_YoY]
%
%   3. recursively forecast through max_h quarters
%
% Future ENSO is held at its value at the report quarter.
%
% Adds:
%
%   VARX_GDP
%   VARX_CPI
%   VARX_FX
%   VARX_EX
%
% to Treg, matched according to forecast horizon h.


% ============================================================
% Settings
% ============================================================

Ynames = [
    "GDP_YoY"
    "CPI_YoY"
    "FX_YoY"
    "EX_YoY"
];

Xname = "ENSO";

p = 1;


% ============================================================
% Output columns
% ============================================================

nreg = height(Treg);

Treg.VARX_GDP = nan(nreg,1);
Treg.VARX_CPI = nan(nreg,1);
Treg.VARX_FX  = nan(nreg,1);
Treg.VARX_EX  = nan(nreg,1);


% ============================================================
% Convert macro quarters to comparable representation
% ============================================================

% Change "quarter" below if TM uses a different column name.

qTM = string(TM.quarter);
qTM = string(year(qTM)) + "Q" + string(quarter(qTM));

qREG = string(Treg.report_qtr);


% ============================================================
% Unique forecast origins
% ============================================================

report_list = unique(qREG,'stable');


for ir = 1:length(report_list)

    report = report_list(ir);
    % --------------------------------------------------------
    % Locate report quarter in macro table
    % --------------------------------------------------------

    it = find(qTM == report,1);

    if isempty(it)

        fprintf( ...
            'VARX: report quarter %s not found in TM\n', ...
            report);

        continue

    end


    % --------------------------------------------------------
    % Historical data available at this vintage
    % --------------------------------------------------------

    Y = TM{1:it,cellstr(Ynames)};

    X = TM{1:it,Xname};

    % --------------------------------------------------------
    % Remove leading observations with missing data
    %
    % We require complete observations for all Y and ENSO.
    % --------------------------------------------------------

    valid = ...
        all(isfinite(Y),2) ...
        & isfinite(X);

    first_valid = find(valid,1,'first');

    if isempty(first_valid)
        continue
    end

    Y = Y(first_valid:end,:);
    X = X(first_valid:end,:);

    % --------------------------------------------------------
    % There should not be internal missing observations.
    % --------------------------------------------------------

    valid = ...
        all(isfinite(Y),2) ...
        & isfinite(X);

    Y = Y(valid,:);
    X = X(valid,:);


    T = size(Y,1);
    k = size(Y,2);


    % Need enough observations to estimate:
    %
    % intercept + k lagged Y + ENSO
    %
    if T < 12

        fprintf( ...
            'VARX: insufficient observations for %s\n', ...
            report);

        continue

    end


    % ========================================================
    % Estimate VARX(1)
    %
    % Y(t) = c + Y(t-1)*B_Y + X(t)*B_X
    % ========================================================

    Ydep = Y(2:end,:);

    Z = [
        ones(T-1,1), ...
        Y(1:end-1,:), ...
        X(2:end,:)
    ];


    % OLS
    %
    % dimensions:
    %
    % Beta:
    % (1 + k + 1) x k

    Beta = Z \ Ydep;


    % ========================================================
    % Recursive forecast
    % ========================================================

    Yhat = nan(max_h,k);


    y_last = Y(end,:);

    % No future ENSO:
    % hold it at report-quarter value.

    x_last = X(end,:);


    for h = 1:max_h

        zf = [
            1, ...
            y_last, ...
            x_last
        ];

        y_next = (zf * Beta);

        Yhat(h,:) = y_next;

        % Recursive VAR forecast
        y_last = y_next;

    end


    % ========================================================
    % Put forecasts into corresponding Treg rows
    % ========================================================

    rows = find(qREG == report);


    for ii = rows'

        h = Treg.horizon(ii);

        if ...
            h < 1 ...
            || h > max_h
            continue
        end


        Treg.VARX_GDP(ii) = Yhat(h,1);
        Treg.VARX_CPI(ii) = Yhat(h,2);
        Treg.VARX_FX(ii)  = Yhat(h,3);
        Treg.VARX_EX(ii)  = Yhat(h,4);

    end

end

end


function [Tcoef,Treg] = fit_CB_KF_ENSO( ...
    country_code, variable_name, TCB, TKF, TM, flag_previous_ENSO)
%FIT_CB_KF_ENSO
%
% Fit:
%
%   actual ~ KF_forecast + CB_forecast + ENSO
%
% separately by forecast horizon for one country and variable.
%
% Inputs
% ------
% country_code       e.g. "BRA"
% variable_name      "CPI" or "GDP"
% TCB                standardized central-bank forecast table
% TKF                standardized KF forecast table
% TM                 macro panel
% flag_previous_ENSO 0 = ENSO at forecast origin
%                    1 = ENSO one quarter before forecast origin
%
% Outputs
% -------
% Tcoef  one row per horizon containing regression coefficients
%
% Treg   matched observations used for regression


if nargin < 6
    flag_previous_ENSO = 0;
end


%% ============================================================
% Standardize types
%% ============================================================

country_code  = string(country_code);
variable_name = upper(string(variable_name));

TCB.country  = string(TCB.country);
TCB.report   = string(TCB.report);
TCB.target   = string(TCB.target);
TCB.variable = upper(string(TCB.variable));

TKF.country  = string(TKF.country);
TKF.report   = string(TKF.report);
TKF.target   = string(TKF.target);
TKF.variable = upper(string(TKF.variable));

TM.country = string(TM.country);


%% ============================================================
% Select country and variable
%% ============================================================

CB = TCB( ...
    TCB.country == country_code & ...
    TCB.variable == variable_name, :);

KF = TKF( ...
    TKF.country == country_code & ...
    TKF.variable == variable_name, :);


%% ============================================================
% Keep needed forecast columns and rename
%% ============================================================

CB = CB(:, ...
    {'country','report','target','h','forecast'});

CB.Properties.VariableNames{'forecast'} = ...
    'CB_forecast';


KF = KF(:, ...
    {'country','report','target','h','forecast'});

KF.Properties.VariableNames{'forecast'} = ...
    'KF_forecast';


%% ============================================================
% Match CB and KF forecasts
%
% Each row now represents the same:
%
%   country
%   report vintage
%   target quarter
%   forecast horizon
%% ============================================================

Treg = innerjoin( ...
    CB, KF, ...
    'Keys',{'country','report','target','h'});


%% ============================================================
% Macro quarter labels
%% ============================================================

TM = TM(TM.country == country_code,:);

TM.target_qtr = ...
    string(year(TM.quarter)) + ...
    "Q" + ...
    string(quarter(TM.quarter));


%% ============================================================
% Add actual outcome and ENSO
%% ============================================================

n = height(Treg);

actual = nan(n,1);
ENSO   = nan(n,1);


for i = 1:n

    % --------------------------------------------------------
    % Actual outcome at target quarter
    % --------------------------------------------------------

    j = find( ...
        TM.target_qtr == Treg.target(i), ...
        1);

    if ~isempty(j)

        switch variable_name

            case "CPI"
                actual(i) = TM.CPI_YoY(j);

            case "GDP"
                actual(i) = TM.GDP_YoY(j);

            otherwise
                error( ...
                    "Unknown variable: %s", ...
                    variable_name);
        end
    end


    % --------------------------------------------------------
    % ENSO at forecast origin
    % --------------------------------------------------------

    if flag_previous_ENSO

        q_enso = ...
            qnum(Treg.report(i)) - 1;

        enso_qtr = ...
            qstring(q_enso);

    else

        enso_qtr = ...
            Treg.report(i);

    end


    j = find( ...
        TM.target_qtr == enso_qtr, ...
        1);

    if ~isempty(j)
        ENSO(i) = TM.ENSO(j);
    end

end


Treg.actual = actual;
Treg.ENSO   = ENSO;


%% ============================================================
% Remove incomplete observations
%% ============================================================

Treg = Treg( ...
    ~isnan(Treg.actual) & ...
    ~isnan(Treg.KF_forecast) & ...
    ~isnan(Treg.CB_forecast) & ...
    ~isnan(Treg.ENSO), :);


%% ============================================================
% Regression by horizon
%% ============================================================

horizons = unique(Treg.h);
horizons = sort(horizons);


H       = zeros(0,1);
N       = zeros(0,1);

b0      = zeros(0,1);
b_KF    = zeros(0,1);
b_CB    = zeros(0,1);
b_ENSO  = zeros(0,1);

p_KF    = zeros(0,1);
p_CB    = zeros(0,1);
p_ENSO  = zeros(0,1);

R2      = zeros(0,1);
adjR2   = zeros(0,1);


fprintf( ...
    '\n%s %s: actual ~ KF + CB + ENSO\n', ...
    country_code, variable_name);


for k = 1:length(horizons)

    h = horizons(k);

    T = Treg(Treg.h == h,:);

    % Four coefficients means we should not try fitting
    % extremely small samples.
    if height(T) < 6
        continue
    end


    mdl = fitlm( ...
        T, ...
        'actual ~ KF_forecast + CB_forecast + ENSO');


    C = mdl.Coefficients;


    H(end+1,1)      = h;
    N(end+1,1)      = height(T);

    b0(end+1,1)     = C.Estimate(1);
    b_KF(end+1,1)   = C.Estimate(2);
    b_CB(end+1,1)   = C.Estimate(3);
    b_ENSO(end+1,1) = C.Estimate(4);

    p_KF(end+1,1)   = C.pValue(2);
    p_CB(end+1,1)   = C.pValue(3);
    p_ENSO(end+1,1) = C.pValue(4);

    R2(end+1,1)     = mdl.Rsquared.Ordinary;
    adjR2(end+1,1)  = mdl.Rsquared.Adjusted;


    fprintf( ...
        '\nh = %d, N = %d\n', ...
        h, height(T));

    disp(C)

end


%% ============================================================
% Coefficient table
%% ============================================================

country = repmat( ...
    country_code, ...
    length(H),1);

variable = repmat( ...
    variable_name, ...
    length(H),1);


Tcoef = table( ...
    country, ...
    variable, ...
    H, ...
    N, ...
    b0, ...
    b_KF, ...
    b_CB, ...
    b_ENSO, ...
    p_KF, ...
    p_CB, ...
    p_ENSO, ...
    R2, ...
    adjR2, ...
    'VariableNames',{ ...
        'country', ...
        'variable', ...
        'h', ...
        'N', ...
        'intercept', ...
        'beta_KF', ...
        'beta_CB', ...
        'beta_ENSO', ...
        'p_KF', ...
        'p_CB', ...
        'p_ENSO', ...
        'R2', ...
        'adjR2'});


fprintf('\nCoefficient summary\n')
disp(Tcoef)

end


function fitlm_ENSO(variable_name,Treg)

    for h = 1:5
        idx = ...
            Treg.variable == variable_name & ...
            Treg.horizon == h;

        T = Treg(idx,:);

        if height(T) < 5
            continue
        end

        mdl = fitlm(T,'error ~ ENSO');

        fprintf('\n%s, horizon = %d quarters\n',variable_name,h)
        disp(mdl.Coefficients)
    end

end


function plot_ENSO_error(variable_name,flag_CPI,flag_GDP,flag_KF,Treg,hs,figno,ttl_in)

    try ttl = ttl_in; catch ttl = ""; end

    fig = figure(figno); fig.Name = variable_name; tl = tiledlayout('flow');

    for h=hs
        idx = ...
            Treg.variable == variable_name & ...
            Treg.horizon == h;

        T = Treg(idx,:);

        if height(T) < 5
            fprintf('Not enough observations for %s, horizon = %d\n', ...
                variable_name,h);
            continue
        end

        % --- Regression
        mdl_spec  = 'error ~ ENSO';
        var_names = {'ENSO'};
        p_fmt     = '%.2f %.2f';
        if flag_CPI, mdl_spec = [mdl_spec ' + CPI'];      p_fmt = [p_fmt ' %.2f']; end
        if flag_GDP, mdl_spec = [mdl_spec ' + GDP'];      p_fmt = [p_fmt ' %.2f']; end
        if flag_KF,  mdl_spec = [mdl_spec ' + KF' ];      p_fmt = [p_fmt ' %.2f']; end
%       if flag_KF,  mdl_spec = [mdl_spec ' + VARX_CPI']; p_fmt = [p_fmt ' %.2f']; end

        mdl      = fitlm(T,mdl_spec);
        mdl0     = fitlm(T,'error ~ CB_forecast');           % NG

        % --- Plot data
        nexttile
        if ~any([flag_GDP flag_CPI true])
            scatter(T.ENSO,T.error,'filled'), hold on
            % nexttile, plot(T.ENSO,T.error,'bo-'), hold on

            % --- Plot fitted regression line
            x = linspace(min(T.ENSO),max(T.ENSO),100)';
            y = predict(mdl,table(x,'VariableNames',var_names));

            plot(x,y,'LineWidth',2)
            % --- Reference line for zero forecast error
            yline(0,'--')

            xlabel('ENSO')
            ylabel('Actual - CB Forecast')
        else
            T_error_est = predict(mdl, T);
            Ta          = T.actual;
            Tc          = T.CB_forecast;
            y0          = predict(mdl0,T);
            scatter(Tc + T_error_est,Ta,'filled'), hold on
            scatter(Tc              ,Ta)
%           scatter(y0              ,T0,'filled')           % NG
            plot(ylim,ylim,'-')
            ylabel(sprintf('Actual, h=%d',h)), xlabel('CB, CB + error est')
        end

        title(sprintf('%.2f %.2f',mdl.RMSE,mdl0.RMSE))
        subtitle(sprintf(['p = ' p_fmt],mdl.Coefficients.pValue))

        grid on, hold off

        % --- Display regression results
        fprintf('\n%s, horizon = %d quarters\n',variable_name,h)
        disp(mdl.Coefficients)
    end

    title(tl,variable_name + " " + ttl)
end


function plot_CB_forecasts_ENSO(country_code, variable_name, peak_qtr, ...
                                TCB, TM, ...
                                quarters_before, quarters_after, flag_diff, legend_on)

% ============================================================
% Plot actual macro outcome and central-bank forecast vintages
% around a specified ENSO peak.
%
% Example:
%
%   plot_CB_forecasts_ENSO("BRA","CPI","2023Q4",2,9)
%
% Requires:
%
%   data/<country>/processed/forecasts.csv
%   gvar_panel_streamlit (8 + EGY + PER).csv
%
% Forecast CSV columns:
%
%   country
%   report
%   target
%   variable
%   forecast
%   h
%
% Actual CPI/GDP is taken from the common macro panel.
% ============================================================


arguments
    country_code string
    variable_name string
    peak_qtr string
    TCB table
    TM table
    quarters_before double = 2
    quarters_after double = 9
    flag_diff logical = false
    legend_on logical = false
end


%% ============================================================
% Files
%% ============================================================

% file_CB = fullfile( ...
%     "data", ...
%     country_code, ...
%     "processed", ...
%     "forecasts.csv");
% 
% file_macro = ...
%     "gvar_panel_streamlit (8 + EGY + PER).csv";


%% ============================================================
% Read central-bank forecasts
%% ============================================================

% Convert to strings to make comparisons robust

TCB.country  = string(TCB.country);
TCB.report   = string(TCB.report);
TCB.target   = string(TCB.target);
TCB.variable = string(TCB.variable);


% Keep requested variable

TCB = TCB( ...
    upper(TCB.variable) == upper(variable_name), ...
    :);


if isempty(TCB)

    warning( ...
        "No %s forecasts found for %s.", ...
        variable_name, ...
        country_code);

    return
end


%% ============================================================
% Read actual macro data
%% ============================================================
TM.country = string(TM.country);

TM = TM( ...
    TM.country == country_code, ...
    :);


% Convert dates to YYYYQ#
TM.target_qtr = ...
    string(year(TM.quarter)) ...
    + "Q" ...
    + string(quarter(TM.quarter));


%% ============================================================
% Plot window
%% ============================================================

q_peak = qnum(peak_qtr);

q_start = ...
    q_peak - quarters_before;

q_end = ...
    q_peak + quarters_after;


quarter_numbers = ...
    (q_start:q_end)';

quarter_labels = strings( ...
    length(quarter_numbers),1);

for i = 1:length(quarter_numbers)

    quarter_labels(i) = ...
        qstring(quarter_numbers(i));

end


%% ============================================================
% Actual CPI/GDP
%% ============================================================

actual = nan( ...
    length(quarter_numbers),1);


for i = 1:length(quarter_numbers)

    target_i = ...
        quarter_labels(i);

    j = find( ...
        TM.target_qtr == target_i, ...
        1);

    if isempty(j)
        continue
    end

    switch upper(variable_name)

        case "CPI"

            actual(i) = ...
                TM.CPI_YoY(j);

        case "GDP"

            actual(i) = ...
                TM.GDP_YoY(j);

        otherwise

            error( ...
                "Unknown variable: %s", ...
                variable_name);

    end

end


%% ============================================================
% Select forecast vintages
%
% Keep reports whose origin lies inside plotting window.
%% ============================================================

report_qnum = nan( ...
    height(TCB),1);

for i = 1:height(TCB)

    report_qnum(i) = ...
        qnum(TCB.report(i));

end

TCB.report_qnum = report_qnum;


TCB = TCB( ...
    TCB.report_qnum >= q_start ...
    & ...
    TCB.report_qnum <= q_end, ...
    :);


reports = unique( ...
    TCB.report, ...
    'stable');


%% ============================================================
% Plot
%% ============================================================

% ------------------------------------------------------------
% Actual outcome
% ------------------------------------------------------------

if flag_diff, actual_plot = 0*actual; else actual_plot = actual; end

plot( ...
    quarter_numbers, ...
    actual_plot, ...
    '-k', ...
    'LineWidth',2.5, ...
    'DisplayName',"Actual"), hold on

% ------------------------------------------------------------
% Central-bank forecast trajectories
% ------------------------------------------------------------

for r = 1:length(reports)

    report_i = reports(r);

    T = TCB( ...
        TCB.report == report_i, ...
        :);

    % Convert target quarter to numeric quarter
    q_target = nan( ...
        height(T),1);

    for j = 1:height(T)

        q_target(j) = ...
            qnum(T.target(j));

    end

    % Restrict to plotting window

    q_report_i = qnum(report_i);

    % Only future forecasts; actual value represents h = 0
    keep = ...
        q_target > q_report_i ...
        & ...
        q_target >= q_start ...
        & ...
        q_target <= q_end;

    % keep = ...
    %     q_target >= q_start ...
    %     & ...
    %     q_target <= q_end;

    T = T(keep,:);
    q_target = q_target(keep);


    if isempty(T)
        continue
    end


    % Sort chronologically

    [q_target, idx] = sort(q_target);

    T = T(idx,:);

    % ------------------------------------------------------------
    % Add actual value at forecast origin
    % ------------------------------------------------------------

    j0 = find( ...
        quarter_numbers == q_report_i, ...
        1);

    if ~isempty(j0) && ~isnan(actual(j0))

        % Start trajectory with actual value at report quarter
        q_plot = [q_report_i; q_target];
        y_plot = [actual(j0); T.forecast];

    else

        q_plot = q_target;
        y_plot = T.forecast;

    end

    if flag_diff, y_plot = y_plot - actual(ismember(quarter_numbers,q_plot)); end
    
    % ------------------------------------------------------------
    % Plot forecast trajectory
    % ------------------------------------------------------------

    h = plot( ...
        q_plot, ...
        y_plot, ...
        '-o', ...
        'LineWidth',1.0, ...
        'MarkerSize',3, ...
        'DisplayName', ...
        "Forecast " + report_i);


    % ------------------------------------------------------------
    % Mark actual value at forecast origin
    % ------------------------------------------------------------

    if ~isempty(j0) && ~isnan(actual(j0))

        plot( ...
            q_report_i, ...
            actual_plot(j0), ...
            'o', ...
            'MarkerEdgeColor',h.Color, ...
            'MarkerFaceColor',h.Color, ...
            'MarkerSize',7, ...
            'HandleVisibility','off');

    end


    % plot( ...
    %     q_target, ...
    %     T.forecast, ...
    %     '-o', ...
    %     'LineWidth',1.0, ...
    %     'MarkerSize',3, ...
    %     'DisplayName', ...
    %     "Forecast " + report_i);

end


% ------------------------------------------------------------
% ENSO peak
% ------------------------------------------------------------

xline( ...
    q_peak, ...
    '--', ...
    "ENSO peak " + peak_qtr, ...
    'LineWidth',1.5, ...
    'HandleVisibility','off');


%% ============================================================
% Formatting
%% ============================================================

xticks(quarter_numbers)

xticklabels(quarter_labels)

xtickangle(45)

grid on
box on

xlabel("Quarter")

switch upper(variable_name)

    case "CPI"
        if flag_diff
            ylabel("difference")
        else
            ylabel("CPI YoY (%)")
        end

    case "GDP"
        ylabel("GDP YoY (%)")
end


title( ...
    country_code ...
    + " " ...
    + variable_name ...
    + " around " ...
    + peak_qtr)


if legend_on, legend('Location','bestoutside'); end


hold off

end

%% ============================================================
% Helper functions
%% ============================================================

function TKF = read_KF_forecasts(file_KF)
%READ_KF_FORECASTS Read and standardize KF-EM forecast data.
%
%   TKF = read_KF_forecasts(file_KF)
%
% Converts the KF-EM forecast CSV into the same basic format used
% for the central-bank forecast tables:
%
%   country   report   target   variable   forecast   h
%
% The KF file is assumed to contain:
%
%   country
%   variable
%   forecast_origin_quarter
%   target_quarter
%   forecast_horizon
%   kf_forecast_value
%   observed_value
%
% The returned table also retains:
%
%   actual
%   error
%
% where:
%
%   error = actual - forecast
%
% Example:
%
%   TKF = read_KF_forecasts('KF_forecasts.csv');


%% ============================================================
% Read file
%% ============================================================

TKF0 = readtable( ...
    file_KF, ...
    'VariableNamingRule','preserve');


%% ============================================================
% Create standardized table
%% ============================================================

TKF = table;

TKF.country = string( ...
    TKF0.country);

TKF.report = string( ...
    TKF0.forecast_origin_quarter);

TKF.target = string( ...
    TKF0.target_quarter);

TKF.variable = string( ...
    TKF0.variable);

TKF.forecast = ...
    TKF0.kf_forecast_value;

TKF.forecast_enso_zero = ...
    TKF0.kf_forecast_value_enso_zero;

TKF.h = ...
    TKF0.forecast_horizon;


%% ============================================================
% Standardize variable names
%% ============================================================

TKF.variable( ...
    TKF.variable == "GDP_YoY") = "GDP";

TKF.variable( ...
    TKF.variable == "CPI_YoY") = "CPI";


%% ============================================================
% Retain observed values
%% ============================================================

if ismember( ...
        'observed_value', ...
        TKF0.Properties.VariableNames)

    TKF.actual = ...
        TKF0.observed_value;

    % Positive error means actual outcome was higher
    % than the KF forecast.
    TKF.error = ...
        TKF.actual - TKF.forecast;

end


%% ============================================================
% Sort
%% ============================================================

TKF = sortrows( ...
    TKF, ...
    {'country','variable','report','target'});

end

function q = qnum(s)

    s = char(s);

    yr = str2double(s(1:4));
    qr = str2double(s(end));

    q = 4*yr + qr;

end

function s = qstring(q)

    yr = floor((q-1)/4);
    qr = q - 4*yr;

    s = string(sprintf('%dQ%d',yr,qr));

end