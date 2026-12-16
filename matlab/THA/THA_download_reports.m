%% Download Bank of Thailand Monetary Policy Reports
% Tries both MPR_YYYY_Q#.pdf and IR_YYYY_Q#.pdf
% and downloads whichever one exists.

clear; clc;

baseURL = ['https://www.bot.or.th/content/dam/bot/documents/en/' ...
           'our-roles/monetary-policy/mpc-publication/' ...
           'monetary-policy-report/'];

% Folder where PDFs will be saved
outputFolder = '../../data/THA/raw';

if ~exist(outputFolder, 'dir')
    mkdir(outputFolder);
end

% Range of reports
startYear    = 2026;
startQuarter = 1;

endYear      = 2000;
endQuarter   = 3;

% Possible filename prefixes
prefixes = {'MPR', 'IR'};

%% Loop backwards through quarters

year = startYear;
quarter = startQuarter;

while (year > endYear) || ...
      (year == endYear && quarter >= endQuarter)

    fprintf('\nChecking %d Q%d...\n', year, quarter);

    downloaded = false;

    % Try MPR first, then IR
    for p = 1:length(prefixes)

        prefix = prefixes{p};

        filename = sprintf('%s_%d_Q%d.pdf', ...
                           prefix, year, quarter);

        url = [baseURL filename];

        localFile = fullfile(outputFolder, filename);

        fprintf('  Trying %s ... ', filename);

        try
            % Download to a temporary file first
            tempFile = [tempname '.pdf'];

            websave(tempFile, url);

            % Check that what we received looks like a PDF
            fid = fopen(tempFile, 'r');
            header = fread(fid, 4, '*char')';
            fclose(fid);

            if strcmp(header, '%PDF')

                movefile(tempFile, localFile);

                fprintf('SUCCESS\n');

                downloaded = true;
                break

            else
                fprintf('not a PDF\n');
                delete(tempFile);
            end

        catch
            fprintf('not found\n');

            if exist('tempFile', 'var') && exist(tempFile, 'file')
                delete(tempFile);
            end
        end
    end

    if ~downloaded
        fprintf('  *** No report found for %d Q%d ***\n', ...
                year, quarter);
    end

    %% Move backward one quarter

    quarter = quarter - 1;

    if quarter == 0
        quarter = 4;
        year = year - 1;
    end
end

fprintf('\nFinished.\n');